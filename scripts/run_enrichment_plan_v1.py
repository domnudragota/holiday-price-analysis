import argparse
import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path

from run_enrichment_plan import (
    read_csv,
    record_redirect,
    write_csv,
)

from holiday_scraper.http import HttpClient
from holiday_scraper.sources.christian_tour.collection import (
    build_hotel_request,
    collect_hotel_details,
)
from holiday_scraper.sources.christian_tour.hotels import (
    HotelRedirect,
    parse_hotel_details,
)
from holiday_scraper.sources.christian_tour.offers import parse_offer
from holiday_scraper.storage import export_hotels

RAW = Path("data/raw")
PLAN = Path("data/processed/enrichment_plan_v1.csv")
CACHE = RAW / "v1-hotel-enrichment"


def recover_cached_hotels(root, selected_ids):
    recovered = {}
    provenance = {}

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue

        try:
            raw = path.read_bytes()
            payload = json.loads(raw)
        except (ValueError, UnicodeError):
            continue

        if not isinstance(payload, dict):
            continue

        hotel = payload.get("hotel")

        if not isinstance(hotel, dict):
            continue

        hotel_id = str(hotel.get("id"))

        if hotel_id not in selected_ids:
            continue

        details = parse_hotel_details(payload)

        if hotel_id in recovered:
            if recovered[hotel_id] != details:
                raise ValueError(f"Conflicting cached details for hotel {hotel_id}")
            continue

        recovered[hotel_id] = details

        provenance[hotel_id] = {
            "path": str(path),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }

    return recovered, provenance


def selected_offer(selected):
    offer = parse_offer(
        {
            "hotel_id": selected["source_hotel_id"],
            "url": selected["offer_url"],
        }
    )

    # Validate the request before collection.
    build_hotel_request(offer)

    return offer


def save_progress(
    args,
    plan,
    hotels,
    unavailable,
    provenance,
    client,
    interrupted,
):
    output = args.output_dir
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
        "plan": str(args.plan),
        "plan_sha256": hashlib.sha256(args.plan.read_bytes()).hexdigest(),
        "live_enabled": args.live,
        "interrupted": interrupted,
        "selected_hotels": len(plan),
        "available_hotels": len(hotels),
        "unavailable_hotels": len(unavailable),
        "pending_hotels": len(pending),
        "legacy_cache_hits": len(provenance),
        "cache_provenance": provenance,
        "network_requests": client.request_count,
        "cache_hits": client.cache_hits,
        "request_budget": client.max_requests,
        "responses": client.access_log,
    }

    (output / "enrichment_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\n=== ENRICHMENT V1 SUMMARY ===")
    print("Selected hotels:", len(plan))
    print("Available hotels:", len(hotels))
    print("Unavailable hotels:", len(unavailable))
    print("Pending hotels:", len(pending))
    print("Legacy cache hits:", len(provenance))
    print("Network requests:", client.request_count)
    print("HTTP cache hits:", client.cache_hits)
    print("Output:", output)


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--plan", type=Path, default=PLAN)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--max-requests", type=int)
    parser.add_argument("--delay", type=float, default=2.0)

    args = parser.parse_args()

    if args.output_dir.exists():
        parser.error("Output directory already exists")

    if args.max_requests is not None and args.max_requests < 1:
        parser.error("Request budget must be positive")

    if not math.isfinite(args.delay) or args.delay < 0:
        parser.error("Delay must be finite and non-negative")

    if args.live:
        if args.max_requests is None:
            parser.error("Live collection requires an explicit budget")

        if args.delay < 2:
            parser.error("Live collection requires at least 2 seconds delay")

    plan = read_csv(args.plan)

    if not plan:
        parser.error("Empty enrichment plan")

    if any(row["agency"] != "christian-tour" for row in plan):
        parser.error("Unsupported agency in enrichment plan")

    selected_ids = {row["source_hotel_id"] for row in plan}

    if "" in selected_ids or len(selected_ids) != len(plan):
        parser.error("Invalid or duplicate hotel IDs")

    if args.max_requests is not None:
        if args.max_requests > len(plan):
            parser.error("Request budget exceeds plan size")

    offers = {row["source_hotel_id"]: selected_offer(row) for row in plan}

    hotels, provenance = recover_cached_hotels(
        RAW,
        selected_ids,
    )

    unavailable = {}
    pending = []

    client = HttpClient(
        cache_dir=CACHE,
        offline=True,
        delay=args.delay,
        max_requests=args.max_requests or 1,
        allowed_origins=({"https://christiantour.ro"} if args.live else None),
    )

    interrupted = True

    try:
        # Phase 1: cache-only recovery.
        for selected in plan:
            hotel_id = selected["source_hotel_id"]

            if hotel_id in hotels:
                continue

            try:
                hotels[hotel_id] = collect_hotel_details(
                    client,
                    offers[hotel_id],
                )
            except FileNotFoundError:
                pending.append(selected)
            except HotelRedirect as error:
                record_redirect(
                    selected,
                    error,
                    unavailable,
                )

        print("Cached hotels:", len(hotels))
        print("Pending hotels:", len(pending))

        # Phase 2: explicitly enabled network collection.
        if args.live and pending:
            client.offline = False

            for selected in pending:
                if client.request_count >= client.max_requests:
                    print("Global request budget reached")
                    break

                hotel_id = selected["source_hotel_id"]

                print(f"Collecting: {selected['hotel_name']} (ID: {hotel_id})")

                try:
                    hotels[hotel_id] = collect_hotel_details(
                        client,
                        offers[hotel_id],
                    )
                except HotelRedirect as error:
                    record_redirect(
                        selected,
                        error,
                        unavailable,
                    )

        interrupted = False

    finally:
        client.close()

        save_progress(
            args,
            plan,
            hotels,
            unavailable,
            provenance,
            client,
            interrupted,
        )


if __name__ == "__main__":
    main()
