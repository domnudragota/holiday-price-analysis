import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

BASE_DATASET = Path("data/processed/snapshots/pilot-v0.1/dataset.csv")
OUTPUT_DIR = Path("data/processed/combined-v1")

IDENTITY_FIELDS = (
    "agency",
    "source_hotel_id",
    "departure_date",
    "return_date",
    "nights",
    "adults",
    "children",
    "transport",
    "departure_airport",
    "arrival_airport",
    "airlines",
    "transfer",
)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError(f"Missing schema: {path}")

        return reader.fieldnames, list(reader)


def write_csv(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def hotel_key(row):
    return row["agency"], row["source_hotel_id"]


def offer_key(row):
    return tuple(row[field] for field in IDENTITY_FIELDS)


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_hotel_details(
    path,
    detail_columns,
    hotel_details,
    allowed_keys,
):
    fields, records = read_csv(path)

    required_fields = {
        "agency",
        "source_hotel_id",
        *(
            column.removeprefix("detail_")
            for column in detail_columns
            if column.startswith("detail_")
        ),
    }

    missing_fields = required_fields - set(fields)

    if missing_fields:
        raise ValueError(f"Missing enrichment columns: {sorted(missing_fields)}")

    for record in records:
        key = hotel_key(record)

        if not all(key):
            raise ValueError("Invalid hotel identifier")

        if key not in allowed_keys:
            raise ValueError(f"Unknown enriched hotel: {key}")

        details = {
            "hotel_details_available": "True",
            **{
                column: record[column.removeprefix("detail_")]
                for column in detail_columns
                if column.startswith("detail_")
            },
        }

        if key in hotel_details and hotel_details[key] != details:
            raise ValueError(f"Conflicting hotel details: {key}")

        hotel_details[key] = details


def merge_dataset(
    base_path,
    batches,
    output_dir,
    enrichment_files=None,
):
    enrichment_files = enrichment_files or []
    columns, rows = read_csv(base_path)

    detail_columns = [
        column
        for column in columns
        if column.startswith("detail_") or column == "hotel_details_available"
    ]

    offer_columns = [column for column in columns if column not in detail_columns]

    hotel_details = {}
    seen_offers = {offer_key(row) for row in rows}

    for row in rows:
        row["source_batch"] = str(base_path)

        if row["hotel_details_available"] != "True":
            continue

        key = hotel_key(row)
        details = {column: row[column] for column in detail_columns}

        if key in hotel_details and hotel_details[key] != details:
            raise ValueError(f"Conflicting hotel details: {key}")

        hotel_details[key] = details

    review = []
    batch_reports = []

    for batch in batches:
        fields, records = read_csv(batch)

        if set(fields) != set(offer_columns):
            raise ValueError(f"Incompatible offer schema: {batch}")

        added = 0
        needs_review = 0

        for record in records:
            key = offer_key(record)

            row = {
                **record,
                **{column: "" for column in detail_columns},
                "hotel_details_available": "False",
                "source_batch": str(batch),
            }

            if not all(hotel_key(record)):
                review.append(
                    {
                        **row,
                        "review_reason": "missing_hotel_identity",
                    }
                )
                needs_review += 1
                continue

            if key in seen_offers:
                review.append(
                    {
                        **row,
                        "review_reason": "existing_offer_identity",
                    }
                )
                needs_review += 1
                continue

            seen_offers.add(key)
            rows.append(row)
            added += 1

        batch_reports.append(
            {
                "source": str(batch),
                "sha256": fingerprint(batch),
                "input_offers": len(records),
                "added_offers": added,
                "review_offers": needs_review,
            }
        )
    allowed_keys = {hotel_key(row) for row in rows}

    for path in enrichment_files:
        load_hotel_details(
            path,
            detail_columns,
            hotel_details,
            allowed_keys,
        )

    # Reuse known hotel information across all offers.
    for row in rows:
        details = hotel_details.get(hotel_key(row))

        if details is not None:
            row.update(details)

    output_columns = [*columns, "source_batch"]

    write_csv(
        output_dir / "dataset.csv",
        output_columns,
        rows,
    )

    write_csv(
        output_dir / "offers_review.csv",
        [*output_columns, "review_reason"],
        review,
    )

    enriched = sum(row["hotel_details_available"] == "True" for row in rows)

    manifest = {
        "base_dataset": str(base_path),
        "base_sha256": fingerprint(base_path),
        "batches": batch_reports,
        "enrichment_files": [
            {
                "source": str(path),
                "sha256": fingerprint(path),
            }
            for path in enrichment_files
        ],
        "total_offers": len(rows),
        "unique_hotels": len({hotel_key(row) for row in rows}),
        "enriched_offers": enriched,
        "enriched_hotels": len(hotel_details),
        "review_offers": len(review),
        "countries": dict(Counter(row["country"] for row in rows)),
    }

    (output_dir / "merge_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(json.dumps(manifest, indent=2, ensure_ascii=False))

    return manifest


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--base",
        type=Path,
        default=BASE_DATASET,
    )

    parser.add_argument(
        "--batch",
        type=Path,
        action="append",
        required=True,
    )

    parser.add_argument(
        "--hotels",
        type=Path,
        action="append",
        default=[],
        help="Additional hotel enrichment results",
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
    )

    args = parser.parse_args()

    merge_dataset(
        args.base,
        args.batch,
        args.output_dir,
        enrichment_files=args.hotels,
    )


if __name__ == "__main__":
    main()
