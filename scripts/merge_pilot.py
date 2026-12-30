import csv
from collections import Counter
from pathlib import Path

BASE_DIR = Path("data/processed")

BASE_DATASETS = [
    "live-pilot",
    "pilot-creta",
    "pilot-sunny-beach-all",
    "pilot-halkidiki",
    "pilot-bodrum",
    "pilot-albena",
]

ENRICHED_DATASETS = [
    "pilot-creta-selected",
    "pilot-sunny-beach",
    "pilot-halkidiki-selected",
    "pilot-bodrum-selected",
    "pilot-albena-selected",
]

ENRICHMENT_RESULTS = BASE_DIR / "enrichment-results" / "hotels.csv"


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        return reader.fieldnames, list(reader)


def read_dataset(name):
    return read_csv(BASE_DIR / name / "dataset.csv")


def register_hotel_details(index, key, details):
    previous = index.get(key)

    if previous is not None and previous != details:
        raise ValueError(f"Conflicting hotel details: {key}")

    index[key] = details


def load_enrichment_results(hotel_details, detail_columns):
    if not ENRICHMENT_RESULTS.exists():
        print("No additional enrichment results found")
        return

    fields, records = read_csv(ENRICHMENT_RESULTS)

    required_fields = {
        "agency",
        "source_hotel_id",
        *(
            column.removeprefix("detail_")
            for column in detail_columns
            if column.startswith("detail_")
        ),
    }

    missing_fields = required_fields - set(fields or [])

    if missing_fields:
        raise ValueError(f"Missing enrichment columns: {sorted(missing_fields)}")

    previous_count = len(hotel_details)

    for record in records:
        key = (
            record["agency"],
            record["source_hotel_id"],
        )

        if not all(key):
            raise ValueError("Invalid hotel identifier")

        details = {
            "hotel_details_available": "True",
            **{
                column: record[column.removeprefix("detail_")]
                for column in detail_columns
                if column.startswith("detail_")
            },
        }

        register_hotel_details(
            hotel_details,
            key,
            details,
        )

    print("Enrichment records loaded:", len(records))
    print(
        "New enriched hotels:",
        len(hotel_details) - previous_count,
    )


def main():
    columns, _ = read_dataset(BASE_DATASETS[0])

    if not columns:
        raise ValueError("Missing dataset schema")

    detail_columns = [
        column
        for column in columns
        if column.startswith("detail_") or column == "hotel_details_available"
    ]

    rows = []
    hotel_details = {}

    # Load original offers and initial hotel details.
    for name in BASE_DATASETS + ENRICHED_DATASETS:
        fields, records = read_dataset(name)

        if fields != columns:
            raise ValueError(f"Incompatible schema: {name}")

        if name in BASE_DATASETS:
            rows.extend(records)

        for row in records:
            if row["hotel_details_available"] != "True":
                continue

            key = (
                row["agency"],
                row["source_hotel_id"],
            )

            details = {column: row[column] for column in detail_columns}

            register_hotel_details(
                hotel_details,
                key,
                details,
            )

    # Integrate results from the enrichment executor.
    load_enrichment_results(
        hotel_details,
        detail_columns,
    )

    hotel_keys = {
        (row["agency"], row["source_hotel_id"])
        for row in rows
        if row["source_hotel_id"]
    }

    unknown_hotels = set(hotel_details) - hotel_keys

    if unknown_hotels:
        raise ValueError(
            f"Enriched hotels missing from base dataset: {sorted(unknown_hotels)}"
        )

    # Join hotel information to the original offers.
    for row in rows:
        key = (
            row["agency"],
            row["source_hotel_id"],
        )

        if key in hotel_details:
            row.update(hotel_details[key])

    output = BASE_DIR / "combined-pilot" / "dataset.csv"
    output.parent.mkdir(parents=True, exist_ok=True)

    with output.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=columns,
        )
        writer.writeheader()
        writer.writerows(rows)

    enriched_offers = sum(row["hotel_details_available"] == "True" for row in rows)

    print("\n=== DATASET SUMMARY ===")
    print("Offers:", len(rows))
    print("Columns:", len(columns))
    print("Unique hotels:", len(hotel_keys))
    print("Enriched hotels:", len(hotel_details))
    print("Enriched offers:", enriched_offers)
    print("Offers without details:", len(rows) - enriched_offers)

    if rows:
        print(
            "Enrichment coverage:",
            f"{enriched_offers / len(rows):.2%}",
        )

    print(
        "\nCountries:",
        dict(Counter(row["country"] for row in rows)),
    )

    print(
        "Transport:",
        dict(Counter(row["transport"] for row in rows)),
    )

    print("\n=== ENRICHMENT BY COUNTRY ===")

    for country in sorted({row["country"] for row in rows}):
        country_rows = [row for row in rows if row["country"] == country]

        enriched = sum(row["hotel_details_available"] == "True" for row in country_rows)

        print(
            f"{country}: "
            f"{enriched}/{len(country_rows)} "
            f"({enriched / len(country_rows):.1%})"
        )

    print("\nOutput:", output)


if __name__ == "__main__":
    main()
