import csv
import json

from holiday_scraper.sources.christian_tour import parse_offer
from holiday_scraper.storage import export_offers


def test_export_offers(tmp_path):
    offer = parse_offer(
        {
            "hotel_id": 123,
            "name": "Hotel Test",
            "rooms": ["DOUBLE ROOM"],
            "price": {
                "selling": 500,
                "currency": "EUR",
            },
        }
    )

    output = tmp_path / "offers.csv"
    export_offers([offer], output)

    with output.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))

    assert len(rows) == 1
    assert rows[0]["source_hotel_id"] == "123"
    assert rows[0]["hotel_name"] == "Hotel Test"
    assert float(rows[0]["price_per_person"]) == 500
    assert rows[0]["currency"] == "EUR"
    assert json.loads(rows[0]["rooms"]) == ["DOUBLE ROOM"]
    assert rows[0]["rating"] == ""


def test_export_hotels(tmp_path):
    from holiday_scraper.sources.christian_tour import (
        parse_hotel_details,
    )
    from holiday_scraper.storage import export_hotels

    hotel = parse_hotel_details(
        {
            "hotel": {
                "id": 15560,
                "amenity_groups": [
                    {
                        "name": "General",
                        "amenities": ["Spa"],
                    },
                ],
            },
        }
    )

    output = tmp_path / "hotels.csv"
    export_hotels([hotel], output)

    with output.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))

    assert len(rows) == 1
    assert rows[0]["source_hotel_id"] == "15560"

    groups = json.loads(rows[0]["amenity_groups"])
    assert groups[0]["amenities"] == ["Spa"]
