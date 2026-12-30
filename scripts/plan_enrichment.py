import csv
import random
from collections import Counter
from pathlib import Path

BASE_DIR = Path("data/processed")

SAMPLES = [
    ("live-pilot", "3714", "Antalya", 34),
    ("pilot-bodrum", "168567", "Bodrum", 33),
    ("pilot-creta", "1367", "Creta", 34),
    ("pilot-halkidiki", "204107", "Halkidiki", 33),
    ("pilot-sunny-beach-all", "203988", "Sunny Beach", 45),
    ("pilot-albena", "203990", "Albena", 21),
]

SEED = 42


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def main():
    rng = random.Random(SEED)

    combined = read_csv(BASE_DIR / "combined-pilot" / "dataset.csv")

    enriched_ids = {
        row["source_hotel_id"]
        for row in combined
        if row["hotel_details_available"] == "True"
    }

    plan = []

    for directory, destination_id, name, quota in SAMPLES:
        offers = read_csv(BASE_DIR / directory / "offers.csv")

        already_enriched = [
            row for row in offers if row["source_hotel_id"] in enriched_ids
        ]

        remaining = [
            row for row in offers if row["source_hotel_id"] not in enriched_ids
        ]

        additional = max(0, quota - len(already_enriched))

        selected = already_enriched + rng.sample(
            remaining,
            min(additional, len(remaining)),
        )

        for row in selected:
            plan.append(
                {
                    "country": row["country"],
                    "destination": name,
                    "destination_id": destination_id,
                    "source_hotel_id": row["source_hotel_id"],
                    "hotel_name": row["hotel_name"],
                    "stars": row["stars"],
                    "meal": row["meal"],
                    "price_per_person": row["price_per_person"],
                    "enriched": row["source_hotel_id"] in enriched_ids,
                }
            )

    output = BASE_DIR / "enrichment_plan.csv"

    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(plan[0]),
        )
        writer.writeheader()
        writer.writerows(plan)

    print("Selected hotels:", len(plan))
    print("Already enriched:", sum(row["enriched"] for row in plan))
    print("Pending enrichment:", sum(not row["enriched"] for row in plan))

    print("\nCountry distribution:")
    print(dict(Counter(row["country"] for row in plan)))

    print("\nStars distribution:")
    print(dict(Counter(row["stars"] for row in plan)))

    print("Output:", output)


if __name__ == "__main__":
    main()
