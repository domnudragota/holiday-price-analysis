import argparse
import csv
import json
import math
import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from holiday_scraper.http import HttpClient
from holiday_scraper.sources.christian_tour.collection import (
    collect_hotel_details,
)
from holiday_scraper.sources.christian_tour.hotels import HotelRedirect
from holiday_scraper.sources.christian_tour.offers import parse_offer
from holiday_scraper.storage import export_hotels

PROCESSED = Path("data/processed")
RAW = Path("data/raw")

CACHE_DIRS = {
    "3714": RAW / "live-hotel-smoke",
    "168567": RAW / "live-pilot-bodrum",
    "1367": RAW / "live-pilot-creta",
    "204107": RAW / "live-pilot-halkidiki",
    "203988": RAW / "live-pilot-sunny-beach",
    "203990": RAW / "live-pilot-albena",
}

HOTEL_PATH_PATTERN = re.compile(
    r"^/sejur-oferte-vacante/[^/]+/[^/]+-\d+/[^/]+-(\d+)/?$"
)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def write_csv(path, rows, fieldnames):
    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
        )
        writer.writeheader()
        writer.writerows(rows)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Execute targeted hotel enrichment plan"
    )

    parser.add_argument("--live", action="store_true")
    parser.add_argument("--max-requests", type=int)
    parser.add_argument("--delay", type=float, default=2.0)

    return parser


def collect_selected_hotel(client, selected, offers):
    hotel_id = selected["source_hotel_id"]
    destination_id = selected["destination_id"]

    # Reuse destination cache and global HTTP client.
    client.cache_dir = CACHE_DIRS[destination_id]
    client.cache_dir.mkdir(parents=True, exist_ok=True)

    row = offers[hotel_id]

    offer = parse_offer(
        {
            "hotel_id": hotel_id,
            "url": row["offer_url"],
        }
    )

    return collect_hotel_details(client, offer)


def record_redirect(selected, error, unavailable):
    hotel_id = selected["source_hotel_id"]

    parsed = urlsplit(error.redirect)

    match = HOTEL_PATH_PATTERN.fullmatch(parsed.path)

    # Only recognize redirects to the same hotel's relative URL.
    # Unexpected redirects remain fatal errors.
    if (
        parsed.scheme
        or parsed.netloc
        or parsed.query
        or parsed.fragment
        or match is None
        or match.group(1) != hotel_id
    ):
        raise ValueError(f"Unexpected redirect for hotel {hotel_id}") from error

    unavailable[hotel_id] = {
        **selected,
        "reason": "redirect",
        "redirect": error.redirect,
    }

    print(f"Skipping redirected hotel: {selected['hotel_name']} (ID: {hotel_id})")


def save_progress(
    plan,
    hotels,
    unavailable,
    client,
    args,
    interrupted,
):
    output = PROCESSED / "enrichment-results"
    output.mkdir(parents=True, exist_ok=True)

    pending = [
        row
        for row in plan
        if row["source_hotel_id"] not in hotels
        and row["source_hotel_id"] not in unavailable
    ]

    export_hotels(
        list(hotels.values()),
        output / "hotels.csv",
    )

    write_csv(
        output / "pending.csv",
        pending,
        list(plan[0]),
    )

    write_csv(
        output / "unavailable.csv",
        list(unavailable.values()),
        [*plan[0], "reason", "redirect"],
    )

    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "live_enabled": args.live,
        "interrupted": interrupted,
        "selected_hotels": len(plan),
        "available_hotels": len(hotels),
        "unavailable_hotels": len(unavailable),
        "pending_hotels": len(pending),
        "request_budget": client.max_requests,
        "delay": client.delay,
        "network_requests": client.request_count,
        "cache_hits": client.cache_hits,
        "responses": client.access_log,
    }

    (output / "enrichment_manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )

    print("\n=== ENRICHMENT SUMMARY ===")
    print("Selected hotels:", len(plan))
    print("Available hotels:", len(hotels))
    print("Unavailable hotels:", len(unavailable))
    print("Pending hotels:", len(pending))
    print("Network requests:", client.request_count)
    print("Cache hits:", client.cache_hits)
    print("Request budget:", client.max_requests)
    print("Output:", output)


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.max_requests is not None and args.max_requests < 1:
        parser.error("Request budget must be positive")

    if not math.isfinite(args.delay) or args.delay < 0:
        parser.error("Delay must be finite and non-negative")

    if args.live:
        if args.max_requests is None:
            parser.error("Live collection requires an explicit request budget")

        if args.delay < 2:
            parser.error("Live collection requires at least 2 seconds delay")

    plan = read_csv(PROCESSED / "enrichment_plan.csv")

    if not plan:
        parser.error("Enrichment plan is empty")

    dataset = read_csv(PROCESSED / "combined-pilot" / "dataset.csv")

    offers = {row["source_hotel_id"]: row for row in dataset}

    selected_ids = [row["source_hotel_id"] for row in plan]

    if len(set(selected_ids)) != len(selected_ids):
        parser.error("Duplicate hotel IDs in enrichment plan")

    for selected in plan:
        if selected["source_hotel_id"] not in offers:
            parser.error("Selected hotel missing from dataset")

        if selected["destination_id"] not in CACHE_DIRS:
            parser.error("Unknown destination cache")

    if args.max_requests is not None and args.max_requests > len(plan):
        parser.error("Request budget exceeds enrichment plan size")

    client = HttpClient(
        cache_dir=RAW / "enrichment-cache",
        offline=True,
        delay=args.delay,
        max_requests=args.max_requests or 5,
        allowed_origins=({"https://christiantour.ro"} if args.live else None),
    )

    hotels = {}
    unavailable = {}
    pending = []
    interrupted = True

    try:
        # Phase 1: recover cached hotel details.
        print("=== CACHE PASS ===")

        for selected in plan:
            hotel_id = selected["source_hotel_id"]

            try:
                hotel = collect_selected_hotel(
                    client,
                    selected,
                    offers,
                )

            except FileNotFoundError:
                pending.append(selected)
                continue

            except HotelRedirect as error:
                record_redirect(
                    selected,
                    error,
                    unavailable,
                )
                continue

            hotels[hotel_id] = hotel

        print("Cached hotels:", len(hotels))
        print("Unavailable hotels:", len(unavailable))
        print("Pending hotels:", len(pending))

        # Phase 2: explicitly enabled, bounded collection.
        if args.live and pending:
            print("\n=== COLLECTION PASS ===")

            client.offline = False

            for selected in pending:
                if client.request_count >= client.max_requests:
                    print("Global request budget reached")
                    break

                hotel_id = selected["source_hotel_id"]

                print(
                    f"Collecting: {selected['destination']} / "
                    f"{selected['hotel_name']} "
                    f"(ID: {hotel_id})"
                )

                try:
                    hotel = collect_selected_hotel(
                        client,
                        selected,
                        offers,
                    )

                except HotelRedirect as error:
                    record_redirect(
                        selected,
                        error,
                        unavailable,
                    )
                    continue

                hotels[hotel_id] = hotel

        interrupted = False

    finally:
        client.close()

        save_progress(
            plan,
            hotels,
            unavailable,
            client,
            args,
            interrupted,
        )


if __name__ == "__main__":
    main()
