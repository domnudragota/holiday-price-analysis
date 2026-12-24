import csv
import json
from dataclasses import replace
from unittest.mock import Mock

import pytest

from holiday_scraper.models import Destination
from holiday_scraper.pipeline import run_collection, run_offline
from holiday_scraper.sources import christian_tour
from holiday_scraper.storage import export_dataset


def test_offline_pipeline(tmp_path):
    offer_file = tmp_path / "offers.json"
    hotel_file = tmp_path / "hotel-123.json"
    output = tmp_path / "processed"

    offer_file.write_text(
        json.dumps(
            {
                "data": [
                    {
                        "hotel_id": 123,
                        "price": {"selling": 500},
                    },
                    {
                        "hotel_id": 123,
                        "price": {"selling": 700},
                    },
                    {
                        "hotel_id": 456,
                        "price": {"selling": 300},
                    },
                ]
            }
        )
    )

    hotel_file.write_text(
        json.dumps(
            {
                "hotel": {
                    "id": 123,
                    "amenity_groups": [
                        {
                            "name": "General",
                            "amenities": ["Spa"],
                        },
                    ],
                }
            }
        )
    )

    run_offline(
        source=christian_tour,
        offer_files=[offer_file],
        hotel_files=[hotel_file],
        output_dir=output,
    )

    assert (output / "offers.csv").exists()
    assert (output / "hotels.csv").exists()
    assert (output / "dataset.csv").exists()

    with (output / "dataset.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))

    assert len(rows) == 3

    assert rows[0]["hotel_details_available"] == "True"
    assert rows[1]["hotel_details_available"] == "True"
    assert rows[2]["hotel_details_available"] == "False"

    assert rows[0]["price_per_person"] == "500"
    assert rows[1]["price_per_person"] == "700"

    assert rows[2]["detail_amenity_groups"] == ""

    groups = json.loads(rows[0]["detail_amenity_groups"])
    assert groups[0]["amenities"] == ["Spa"]


def test_join_different_agencies(tmp_path):
    offer = christian_tour.parse_offer({"hotel_id": 123})

    hotel = christian_tour.parse_hotel_details({"hotel": {"id": 123}})

    hotel = replace(hotel, agency="other-agency")

    output = tmp_path / "dataset.csv"
    export_dataset([offer], [hotel], output)

    with output.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))

    assert rows[0]["hotel_details_available"] == "False"


def test_duplicate_hotels(tmp_path):
    hotel = christian_tour.parse_hotel_details({"hotel": {"id": 123}})

    with pytest.raises(ValueError, match="Duplicate hotel"):
        export_dataset(
            [],
            [hotel, hotel],
            tmp_path / "dataset.csv",
        )


def test_collection_pipeline(tmp_path):
    source = Mock()
    client = Mock()

    destinations = [
        Destination(
            agency="christian-tour",
            source_destination_id="1",
            country_slug="turcia-tr",
            destination_slug="destination-one",
            url="https://example.com/one",
        ),
        Destination(
            agency="christian-tour",
            source_destination_id="2",
            country_slug="grecia-gr",
            destination_slug="destination-two",
            url="https://example.com/two",
        ),
    ]

    source.collect_offers.side_effect = [
        [
            christian_tour.parse_offer(
                {
                    "hotel_id": 123,
                    "price": {"selling": 500},
                }
            ),
            christian_tour.parse_offer(
                {
                    "hotel_id": 123,
                    "price": {"selling": 700},
                }
            ),
        ],
        [
            christian_tour.parse_offer(
                {
                    "hotel_id": 456,
                    "price": {"selling": 300},
                }
            ),
        ],
    ]

    source.collect_hotel_details.side_effect = [
        christian_tour.parse_hotel_details({"hotel": {"id": 123}}),
        FileNotFoundError("Hotel not cached"),
    ]

    run_collection(
        source=source,
        client=client,
        destinations=destinations,
        output_dir=tmp_path,
        max_pages=2,
        max_offers=3,
        enrich=True,
    )

    assert source.collect_offers.call_count == 2

    calls = source.collect_offers.call_args_list

    assert calls[0].kwargs["max_offers"] == 3
    assert calls[1].kwargs["max_offers"] == 1

    assert source.collect_hotel_details.call_count == 2

    with (tmp_path / "dataset.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))

    assert len(rows) == 3
    assert rows[0]["hotel_details_available"] == "True"
    assert rows[1]["hotel_details_available"] == "True"
    assert rows[2]["hotel_details_available"] == "False"
