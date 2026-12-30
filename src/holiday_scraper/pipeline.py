import json
from pathlib import Path

from holiday_scraper.http import HttpClient
from holiday_scraper.models import (
    Destination,
    HolidayOffer,
    HotelDetails,
)
from holiday_scraper.storage import (
    export_dataset,
    export_destinations,
    export_hotels,
    export_offers,
)


def export_results(
    offers: list[HolidayOffer],
    hotels: list[HotelDetails],
    output_dir: Path,
) -> None:
    """Export the collected records and print a summary."""

    export_offers(offers, output_dir / "offers.csv")
    export_hotels(hotels, output_dir / "hotels.csv")
    export_dataset(offers, hotels, output_dir / "dataset.csv")

    hotel_keys = {(hotel.agency, hotel.source_hotel_id) for hotel in hotels}

    enriched = sum(
        (offer.agency, offer.source_hotel_id) in hotel_keys for offer in offers
    )

    print(f"\nOffers: {len(offers)}")
    print(f"Hotels: {len(hotels)}")
    print(f"Enriched offers: {enriched}")
    print(f"Offers without hotel details: {len(offers) - enriched}")
    print(f"Output directory: {output_dir}")


def run_offline(
    source,
    offer_files: list[Path],
    hotel_files: list[Path],
    output_dir: Path,
) -> None:
    offers = []
    hotels = []

    for path in offer_files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        offers.extend(source.parse_offers(payload))

    for path in hotel_files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        hotels.append(source.parse_hotel_details(payload))

    export_results(offers, hotels, output_dir)


def run_discovery(
    source,
    html_file: Path,
    output_dir: Path,
) -> None:
    html = html_file.read_text(encoding="utf-8")
    destinations = source.parse_destinations(html)

    export_destinations(
        destinations,
        output_dir / "destinations.csv",
    )

    countries = {d.country_slug for d in destinations}

    print(f"Countries: {len(countries)}")
    print(f"Destinations: {len(destinations)}")
    print(f"Output directory: {output_dir}")


def run_collection(
    source,
    client: HttpClient,
    destinations: list[Destination],
    output_dir: Path,
    max_pages: int = 1,
    max_offers: int = 50,
    enrich: bool = True,
    hotel_ids: set[str] | None = None,
    max_offers_per_destination: int | None = None,
) -> None:
    if max_pages < 1 or max_offers < 1:
        raise ValueError("Collection limits must be positive")

    if not destinations:
        raise ValueError("No destinations selected")

    if max_offers_per_destination is not None:
        if max_offers_per_destination < 1:
            raise ValueError("Per-destination offer limit must be positive")

    offers = []
    hotels = []

    for destination in destinations:
        remaining = max_offers - len(offers)

        if remaining <= 0:
            break

        destination_limit = remaining

        if max_offers_per_destination is not None:
            destination_limit = min(
                remaining,
                max_offers_per_destination,
            )

        print(
            f"Collecting: {destination.country_slug} / {destination.destination_slug}"
        )

        config = source.resolve_destination(
            client,
            destination,
        )

        destination_offers = source.collect_offers(
            client,
            config,
            max_pages=max_pages,
            max_offers=destination_limit,
            hotel_ids=hotel_ids,
        )

        offers.extend(destination_offers)

    if hotel_ids is not None:
        collected_ids = {offer.source_hotel_id for offer in offers}

        missing_ids = hotel_ids - collected_ids

        if missing_ids:
            raise ValueError(
                f"Selected hotels not found: {', '.join(sorted(missing_ids))}"
            )

    if enrich:
        visited = set()

        for offer in offers:
            if offer.source_hotel_id is None:
                continue

            key = (offer.agency, offer.source_hotel_id)

            if key in visited:
                continue

            visited.add(key)

            try:
                hotel = source.collect_hotel_details(
                    client,
                    offer,
                )
            except FileNotFoundError:
                print(f"Hotel not cached: {key}")
                continue

            hotels.append(hotel)

    export_results(offers, hotels, output_dir)
