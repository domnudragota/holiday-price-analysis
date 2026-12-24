import csv
import json
from dataclasses import asdict, fields
from pathlib import Path

from holiday_scraper.models import (
    Destination,
    HolidayOffer,
    HotelDetails,
)


def export_destinations(
    destinations: list[Destination],
    output: Path,
) -> None:
    export_records(destinations, Destination, output)


def serialize_value(value):
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)

    return value


def export_records(records, model, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)

    columns = [field.name for field in fields(model)]

    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()

        for record in records:
            row = {key: serialize_value(value) for key, value in asdict(record).items()}

            writer.writerow(row)


def export_offers(
    offers: list[HolidayOffer],
    output: Path,
) -> None:
    export_records(offers, HolidayOffer, output)


def export_hotels(
    hotels: list[HotelDetails],
    output: Path,
) -> None:
    export_records(hotels, HotelDetails, output)


def export_dataset(
    offers: list[HolidayOffer],
    hotels: list[HotelDetails],
    output: Path,
) -> None:
    hotel_index = {}

    for hotel in hotels:
        key = (hotel.agency, hotel.source_hotel_id)

        if key in hotel_index:
            raise ValueError(f"Duplicate hotel: {key}")

        hotel_index[key] = asdict(hotel)

    offer_columns = [field.name for field in fields(HolidayOffer)]

    hotel_columns = [
        field.name
        for field in fields(HotelDetails)
        if field.name not in ("agency", "source_hotel_id")
    ]

    columns = [
        *offer_columns,
        "hotel_details_available",
        *(f"detail_{name}" for name in hotel_columns),
    ]

    output.parent.mkdir(parents=True, exist_ok=True)

    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()

        for offer in offers:
            key = (offer.agency, offer.source_hotel_id)
            details = hotel_index.get(key)

            row = asdict(offer)
            row["hotel_details_available"] = details is not None

            for column in hotel_columns:
                row[f"detail_{column}"] = (
                    details[column] if details is not None else None
                )

            writer.writerow({key: serialize_value(value) for key, value in row.items()})
