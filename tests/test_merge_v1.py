import csv
import runpy
from pathlib import Path

import pytest

module = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/merge_v1.py")
)

merge_dataset = module["merge_dataset"]

OFFER_FIELDS = [
    *module["IDENTITY_FIELDS"],
    "country",
    "rooms",
    "meal",
    "price_per_person",
    "currency",
]

BASE_FIELDS = [
    *OFFER_FIELDS,
    "hotel_details_available",
    "detail_hotel_name",
]


def make_offer(**overrides):
    return {
        "agency": "christian-tour",
        "source_hotel_id": "100",
        "departure_date": "2027-06-01",
        "return_date": "2027-06-08",
        "nights": "7",
        "adults": "2",
        "children": "0",
        "transport": "flight",
        "departure_airport": "OTP",
        "arrival_airport": "AYT",
        "airlines": "[]",
        "transfer": "True",
        "country": "Turcia",
        "rooms": '["Standard Room"]',
        "meal": "ALL INCLUSIVE",
        "price_per_person": "500",
        "currency": "EUR",
        **overrides,
    }


def write_rows(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@pytest.fixture
def base_dataset(tmp_path):
    path = tmp_path / "base.csv"

    write_rows(
        path,
        BASE_FIELDS,
        [
            {
                **make_offer(),
                "hotel_details_available": "True",
                "detail_hotel_name": "Test Hotel",
            }
        ],
    )

    return path


def test_new_offer_reuses_existing_hotel_details(tmp_path, base_dataset):
    batch = tmp_path / "offers.csv"
    output = tmp_path / "output"

    write_rows(
        batch,
        OFFER_FIELDS,
        [
            make_offer(
                departure_date="2027-07-01",
                return_date="2027-07-08",
                price_per_person="650",
            )
        ],
    )

    manifest = merge_dataset(base_dataset, [batch], output)
    rows = read_rows(output / "dataset.csv")

    assert manifest["total_offers"] == 2
    assert manifest["unique_hotels"] == 1
    assert manifest["enriched_hotels"] == 1
    assert manifest["enriched_offers"] == 2
    assert rows[1]["detail_hotel_name"] == "Test Hotel"
    assert rows[1]["source_batch"] == str(batch)


def test_same_identity_with_different_price_goes_to_review(tmp_path, base_dataset):
    batch = tmp_path / "offers.csv"
    output = tmp_path / "output"

    write_rows(
        batch,
        OFFER_FIELDS,
        [make_offer(price_per_person="700")],
    )

    manifest = merge_dataset(base_dataset, [batch], output)
    review = read_rows(output / "offers_review.csv")

    assert manifest["total_offers"] == 1
    assert manifest["review_offers"] == 1
    assert review[0]["price_per_person"] == "700"
    assert review[0]["review_reason"] == "existing_offer_identity"


def test_new_hotel_is_preserved_without_enrichment(tmp_path, base_dataset):
    batch = tmp_path / "offers.csv"
    output = tmp_path / "output"

    write_rows(
        batch,
        OFFER_FIELDS,
        [make_offer(source_hotel_id="200")],
    )

    manifest = merge_dataset(base_dataset, [batch], output)
    rows = read_rows(output / "dataset.csv")

    assert manifest["total_offers"] == 2
    assert manifest["unique_hotels"] == 2
    assert manifest["enriched_offers"] == 1
    assert rows[1]["hotel_details_available"] == "False"


def test_duplicate_across_batches_goes_to_review(tmp_path, base_dataset):
    first = tmp_path / "first.csv"
    second = tmp_path / "second.csv"
    output = tmp_path / "output"

    offer = make_offer(source_hotel_id="200")

    write_rows(first, OFFER_FIELDS, [offer])
    write_rows(second, OFFER_FIELDS, [offer])

    manifest = merge_dataset(base_dataset, [first, second], output)

    assert manifest["total_offers"] == 2
    assert manifest["review_offers"] == 1


def test_incompatible_schema_is_rejected(tmp_path, base_dataset):
    batch = tmp_path / "invalid.csv"

    write_rows(batch, ["agency"], [{"agency": "test"}])

    with pytest.raises(ValueError, match="Incompatible offer schema"):
        merge_dataset(
            base_dataset,
            [batch],
            tmp_path / "output",
        )


def test_additional_enrichment_is_joined_to_all_offers(tmp_path, base_dataset):
    batch = tmp_path / "offers.csv"
    hotels = tmp_path / "hotels.csv"
    output = tmp_path / "output"

    write_rows(
        batch,
        OFFER_FIELDS,
        [
            make_offer(source_hotel_id="200"),
            make_offer(
                source_hotel_id="200",
                departure_date="2027-07-01",
                return_date="2027-07-08",
            ),
        ],
    )

    write_rows(
        hotels,
        ["agency", "source_hotel_id", "hotel_name"],
        [
            {
                "agency": "christian-tour",
                "source_hotel_id": "200",
                "hotel_name": "New Enriched Hotel",
            }
        ],
    )

    manifest = merge_dataset(
        base_dataset,
        [batch],
        output,
        enrichment_files=[hotels],
    )

    assert manifest["total_offers"] == 3
    assert manifest["enriched_hotels"] == 2
    assert manifest["enriched_offers"] == 3


def test_unknown_enriched_hotel_is_rejected(tmp_path, base_dataset):
    hotels = tmp_path / "hotels.csv"

    write_rows(
        hotels,
        ["agency", "source_hotel_id", "hotel_name"],
        [
            {
                "agency": "christian-tour",
                "source_hotel_id": "999",
                "hotel_name": "Unknown Hotel",
            }
        ],
    )

    with pytest.raises(ValueError, match="Unknown enriched hotel"):
        merge_dataset(
            base_dataset,
            [],
            tmp_path / "output",
            enrichment_files=[hotels],
        )


def test_conflicting_enrichment_is_rejected(tmp_path, base_dataset):
    hotels = tmp_path / "hotels.csv"

    write_rows(
        hotels,
        ["agency", "source_hotel_id", "hotel_name"],
        [
            {
                "agency": "christian-tour",
                "source_hotel_id": "100",
                "hotel_name": "Conflicting Hotel Name",
            }
        ],
    )

    with pytest.raises(ValueError, match="Conflicting hotel details"):
        merge_dataset(
            base_dataset,
            [],
            tmp_path / "output",
            enrichment_files=[hotels],
        )
