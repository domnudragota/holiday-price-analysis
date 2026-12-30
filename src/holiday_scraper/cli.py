"""toti avem cli pentru scrapper :D"""

import argparse
import csv
import json
import math
from datetime import UTC, datetime
from pathlib import Path

from holiday_scraper.http import HttpClient
from holiday_scraper.models import Destination
from holiday_scraper.pipeline import (
    run_collection,
    run_discovery,
    run_offline,
)
from holiday_scraper.sources import christian_tour

SOURCES = {
    "christian-tour": christian_tour,
}

DEFAULT_OUTPUT = Path("data/processed")


def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--source",
        choices=list(SOURCES),
        required=True,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="holiday-scraper",
        description="Holiday package data collection",
    )

    commands = parser.add_subparsers(
        dest="command",
        required=True,
    )

    # Offline processing
    offline = commands.add_parser(
        "offline",
        help="Process locally saved responses",
    )

    add_common_arguments(offline)
    offline.add_argument("--offers", type=Path, nargs="+", required=True)
    offline.add_argument("--hotels", type=Path, nargs="*", default=[])

    # Destination discovery
    discover = commands.add_parser(
        "discover",
        help="Discover destinations from saved HTML",
    )

    add_common_arguments(discover)
    discover.add_argument("--html", type=Path, required=True)

    # Package collection
    collect = commands.add_parser(
        "collect",
        help="Collect holiday packages from cache or bounded live pilot",
    )

    add_common_arguments(collect)

    live_modes = collect.add_mutually_exclusive_group()

    live_modes.add_argument(
        "--live",
        action="store_true",
        help="Enable bounded live pilot collection",
    )

    live_modes.add_argument(
        "--live-batch",
        action="store_true",
        help="Enable bounded live batch collection",
    )

    collect.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_OUTPUT / "destinations.csv",
    )

    collect.add_argument("--country")

    collect.add_argument(
        "--destination",
        action="append",
        help="Destination ID; can be specified multiple times",
    )

    collect.add_argument("--max-destinations", type=int)
    collect.add_argument("--max-pages", type=int, default=1)
    collect.add_argument("--max-offers", type=int, default=50)
    collect.add_argument(
        "--max-offers-per-destination",
        type=int,
        help="Maximum offers collected per destination",
    )
    collect.add_argument("--max-requests", type=int, default=12)
    collect.add_argument("--delay", type=float, default=1.0)
    collect.add_argument("--enrich", action="store_true")

    collect.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("data/raw/cache"),
    )

    collect.add_argument(
        "--hotel-id",
        action="append",
        help="Select a hotel ID; can be specified multiple times",
    )

    return parser


def execute_collection(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
) -> None:
    max_destinations = args.max_destinations

    if max_destinations is None:
        max_destinations = len(set(args.destination)) if args.destination else 1

    if (
        min(
            max_destinations,
            args.max_pages,
            args.max_offers,
            args.max_requests,
        )
        < 1
    ):
        parser.error("Collection limits must be positive")

    if args.max_offers_per_destination is not None:
        if args.max_offers_per_destination < 1:
            parser.error("Per-destination offer limit must be positive")

    if not math.isfinite(args.delay) or args.delay < 0:
        parser.error("Delay must be finite and non-negative")

    # Optional explicit hotel selection.
    hotel_ids = set(args.hotel_id) if args.hotel_id else None

    if hotel_ids is not None:
        if (
            not args.destination
            or len(set(args.destination)) != 1
            or max_destinations != 1
        ):
            parser.error("Hotel selection requires exactly one destination")

        if len(hotel_ids) > args.max_offers:
            parser.error("Selected hotels exceed the offer limit")

        if (
            args.max_offers_per_destination is not None
            and len(hotel_ids) > args.max_offers_per_destination
        ):
            parser.error("Selected hotels exceed the per-destination limit")

    # Restrict live collection to a bounded pilot.
    if args.live:
        if (
            not args.destination
            or len(set(args.destination)) != 1
            or max_destinations != 1
        ):
            parser.error("Live pilot requires exactly one destination")

        if args.max_pages != 1:
            parser.error("Live pilot allows exactly one page")

        if args.max_offers > 3:
            parser.error("Live pilot allows at most 3 offers")

        if args.max_requests > 5:
            parser.error("Live pilot allows at most 5 requests")

        if args.delay < 2:
            parser.error("Live pilot requires a delay of at least 2 seconds")

    # Restrict batch collection to a bounded collection plan.
    if args.live_batch:
        destination_ids = set(args.destination or [])

        if not 1 <= len(destination_ids) <= 4:
            parser.error("Live batch requires 1 to 4 explicit destinations")

        if max_destinations != len(destination_ids):
            parser.error(
                "Live batch destination count must match selected destinations"
            )

        if args.max_pages != 1:
            parser.error("Live batch allows exactly one page per destination")

        if args.max_offers > 160:
            parser.error("Live batch allows at most 160 offers")

        if (
            args.max_offers_per_destination is None
            or args.max_offers_per_destination > 40
        ):
            parser.error("Live batch requires at most 40 offers per destination")

        if args.max_requests > 8:
            parser.error("Live batch allows at most 8 requests")

        if args.delay < 3:
            parser.error("Live batch requires a delay of at least 3 seconds")

        if args.enrich or hotel_ids is not None:
            parser.error("Live batch does not support hotel selection or enrichment")

    # Load and filter destination catalog.
    with args.catalog.open(encoding="utf-8", newline="") as file:
        destinations = [Destination(**row) for row in csv.DictReader(file)]

    destinations = [
        destination
        for destination in destinations
        if destination.agency == args.source
        and (args.country is None or destination.country_slug == args.country)
        and (
            args.destination is None
            or destination.source_destination_id in args.destination
        )
    ]

    if args.destination:
        found_ids = {destination.source_destination_id for destination in destinations}

        missing_ids = set(args.destination) - found_ids

        if missing_ids:
            parser.error(f"Destinations not found: {', '.join(sorted(missing_ids))}")

    if args.live_batch and len(destinations) != max_destinations:
        parser.error("Live batch destination selection is inconsistent")

    destinations = destinations[:max_destinations]

    if not destinations:
        parser.error("No destinations selected")

    # Determine collection mode.
    live = args.live or args.live_batch

    if args.live_batch:
        collection_mode = "live-batch"
    elif args.live:
        collection_mode = "live-pilot"
    else:
        collection_mode = "offline"

    # Use one shared HTTP client and request budget.
    client = HttpClient(
        cache_dir=args.cache_dir,
        offline=not live,
        delay=args.delay,
        max_requests=args.max_requests,
        allowed_origins=({"https://christiantour.ro"} if live else None),
    )

    try:
        run_collection(
            source=SOURCES[args.source],
            client=client,
            destinations=destinations,
            output_dir=args.output_dir,
            max_pages=args.max_pages,
            max_offers=args.max_offers,
            enrich=args.enrich,
            hotel_ids=hotel_ids,
            max_offers_per_destination=args.max_offers_per_destination,
        )

        manifest = {
            "source": args.source,
            "generated_at": datetime.now(UTC).isoformat(),
            "live": live,
            "collection_mode": collection_mode,
            "destination_ids": [
                destination.source_destination_id for destination in destinations
            ],
            "hotel_ids": sorted(hotel_ids) if hotel_ids else None,
            "max_pages": args.max_pages,
            "max_offers": args.max_offers,
            "max_offers_per_destination": args.max_offers_per_destination,
            "max_requests": args.max_requests,
            "delay": args.delay,
            "enrich": args.enrich,
            "network_requests": client.request_count,
            "cache_hits": client.cache_hits,
            "responses": client.access_log,
        }

        manifest_path = args.output_dir / "collection_manifest.json"

        manifest_path.write_text(
            json.dumps(manifest, indent=2),
            encoding="utf-8",
        )

    finally:
        client.close()

        print("\nHTTP statistics:")
        print(f"Network requests: {client.request_count}")
        print(f"Cache hits: {client.cache_hits}")
        print(f"Request budget: {client.max_requests}")


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    source = SOURCES[args.source]

    if args.command == "offline":
        run_offline(
            source=source,
            offer_files=args.offers,
            hotel_files=args.hotels,
            output_dir=args.output_dir,
        )

    elif args.command == "discover":
        run_discovery(
            source=source,
            html_file=args.html,
            output_dir=args.output_dir,
        )

    elif args.command == "collect":
        execute_collection(args, parser)
