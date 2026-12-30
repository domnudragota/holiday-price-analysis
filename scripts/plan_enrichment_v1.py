import argparse
import csv
import random
from collections import Counter, defaultdict
from pathlib import Path

from holiday_scraper.sources.christian_tour.collection import (
    build_hotel_request,
)
from holiday_scraper.sources.christian_tour.offers import parse_offer

DATASET = Path("data/processed/combined-v1/dataset.csv")
OUTPUT = Path("data/processed/enrichment_plan_v1.csv")

PREVIOUS_UNAVAILABLE = Path("data/processed/enrichment-results/unavailable.csv")

SEED = 42


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def hotel_key(row):
    return row["agency"], row["source_hotel_id"]


def location(row):
    return row.get("city") or row.get("region") or "Unknown"


def make_candidate(rows):
    for row in rows:
        offer = parse_offer(
            {
                "hotel_id": row["source_hotel_id"],
                "url": row["offer_url"],
            }
        )

        try:
            _, params = build_hotel_request(offer)
        except ValueError:
            continue

        return {
            "agency": row["agency"],
            "country": row["country"],
            "destination": location(row),
            "destination_id": params["destination_id"],
            "source_hotel_id": row["source_hotel_id"],
            "hotel_name": row["hotel_name"],
            "stars": row["stars"],
            "meal": row["meal"],
            "price_per_person": row["price_per_person"],
            "offer_url": row["offer_url"],
            "offer_count": len(rows),
        }

    return None


def build_plan(rows, unavailable_ids, count, seed=SEED):
    rng = random.Random(seed)

    hotels = defaultdict(list)

    for row in rows:
        key = hotel_key(row)

        if all(key):
            hotels[key].append(row)

    country_total = Counter()
    country_enriched = Counter()

    location_total = Counter()
    location_enriched = Counter()

    candidates = defaultdict(list)

    for key, offers in hotels.items():
        representative = offers[0]

        country = representative["country"]
        area = (country, location(representative))

        country_total[country] += 1
        location_total[area] += 1

        if any(row["hotel_details_available"] == "True" for row in offers):
            country_enriched[country] += 1
            location_enriched[area] += 1
            continue

        if key in unavailable_ids:
            continue

        candidate = make_candidate(offers)

        if candidate is not None:
            candidates[area].append(candidate)

    for area in sorted(candidates):
        rng.shuffle(candidates[area])

    selected_country = Counter()
    selected_location = Counter()

    plan = []

    while len(plan) < count:
        available_areas = [area for area, records in candidates.items() if records]

        if not available_areas:
            break

        available_countries = {area[0] for area in available_areas}

        country = min(
            available_countries,
            key=lambda name: (
                (country_enriched[name] + selected_country[name]) / country_total[name],
                name,
            ),
        )

        area = min(
            (area for area in available_areas if area[0] == country),
            key=lambda key: (
                (location_enriched[key] + selected_location[key]) / location_total[key],
                key,
            ),
        )

        candidate = candidates[area].pop()

        plan.append(candidate)
        selected_country[country] += 1
        selected_location[area] += 1

    return plan


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--count", type=int, default=120)

    args = parser.parse_args()

    if args.count < 1:
        parser.error("Selected hotel count must be positive")

    rows = read_csv(args.dataset)

    unavailable_ids = set()

    if PREVIOUS_UNAVAILABLE.exists():
        unavailable_ids = {
            (
                row.get("agency", "christian-tour"),
                row["source_hotel_id"],
            )
            for row in read_csv(PREVIOUS_UNAVAILABLE)
        }

    plan = build_plan(rows, unavailable_ids, args.count)

    if not plan:
        print("No eligible hotels for enrichment")
        return

    args.output.parent.mkdir(parents=True, exist_ok=True)

    with args.output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(plan[0]),
        )

        writer.writeheader()
        writer.writerows(plan)

    print("Selected hotels:", len(plan))
    print("Known unavailable hotels excluded:", len(unavailable_ids))
    print(
        "Offers covered by selected hotels:",
        sum(row["offer_count"] for row in plan),
    )

    print("\nCountry distribution:")
    print(dict(Counter(row["country"] for row in plan)))

    print("\nLocation distribution:")
    print(dict(Counter(row["destination"] for row in plan)))

    print("\nOutput:", args.output)


if __name__ == "__main__":
    main()
