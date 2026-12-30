import csv
import importlib
import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from holiday_scraper.sources.christian_tour.hotels import (
    parse_hotel_details,
)


@pytest.fixture
def modules(monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))

    planner = importlib.import_module("plan_enrichment_v1")
    executor = importlib.import_module("run_enrichment_plan_v1")

    return planner, executor


def make_row(hotel_id, country="Grecia", **overrides):
    return {
        "agency": "christian-tour",
        "source_hotel_id": str(hotel_id),
        "country": country,
        "city": "Test City",
        "destination": "Test City",
        "hotel_name": f"Hotel {hotel_id}",
        "stars": "4",
        "meal": "BB",
        "price_per_person": "500",
        "offer_url": (
            "https://christiantour.ro/sejur-oferte-vacante/"
            f"grecia-gr/test-200/hotel-{hotel_id}"
        ),
        "hotel_details_available": "False",
        **overrides,
    }


def write_plan(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_planner_excludes_known_hotels_and_duplicates(modules):
    planner, _ = modules

    rows = [
        make_row(1, hotel_details_available="True"),
        make_row(2),
        make_row(2),
        make_row(3),
        make_row(4),
    ]

    unavailable = {("christian-tour", "3")}

    first = planner.build_plan(rows, unavailable, count=10)
    second = planner.build_plan(rows, unavailable, count=10)

    assert first == second

    selected = {row["source_hotel_id"]: row for row in first}

    assert set(selected) == {"2", "4"}
    assert selected["2"]["offer_count"] == 2


def test_recover_cached_hotel(tmp_path, modules):
    _, executor = modules

    payload = {
        "hotel": {
            "id": 100,
            "name": "Cached Hotel",
        }
    }

    (tmp_path / "hotel.json").write_text(
        json.dumps(payload),
        encoding="utf-8",
    )

    hotels, provenance = executor.recover_cached_hotels(tmp_path, {"100"})

    assert hotels["100"].hotel_name == "Cached Hotel"
    assert "sha256" in provenance["100"]


def test_conflicting_cached_details_are_rejected(tmp_path, modules):
    _, executor = modules

    for index, name in enumerate(("Hotel A", "Hotel B")):
        (tmp_path / f"hotel-{index}.json").write_text(
            json.dumps(
                {
                    "hotel": {
                        "id": 100,
                        "name": name,
                    }
                }
            ),
            encoding="utf-8",
        )

    with pytest.raises(
        ValueError,
        match="Conflicting cached details",
    ):
        executor.recover_cached_hotels(tmp_path, {"100"})


@pytest.fixture
def execution_environment(tmp_path, monkeypatch, modules):
    _, executor = modules

    raw = tmp_path / "raw"
    raw.mkdir()

    plan = tmp_path / "plan.csv"
    output = tmp_path / "output"

    write_plan(plan, [make_row(1), make_row(2)])

    client = Mock()
    client.offline = True
    client.request_count = 0
    client.cache_hits = 0
    client.max_requests = 1
    client.access_log = []

    monkeypatch.setattr(executor, "RAW", raw)
    monkeypatch.setattr(executor, "CACHE", raw / "cache")
    monkeypatch.setattr(
        executor,
        "HttpClient",
        Mock(return_value=client),
    )

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_enrichment_plan_v1.py",
            "--plan",
            str(plan),
            "--output-dir",
            str(output),
        ],
    )

    return executor, client, output


def test_offline_execution_leaves_missing_hotels_pending(
    monkeypatch,
    execution_environment,
):
    executor, client, output = execution_environment

    collector = Mock(side_effect=FileNotFoundError)
    monkeypatch.setattr(executor, "collect_hotel_details", collector)

    executor.main()

    manifest = json.loads(
        (output / "enrichment_manifest.json").read_text(encoding="utf-8")
    )

    assert manifest["pending_hotels"] == 2
    assert manifest["available_hotels"] == 0
    assert manifest["network_requests"] == 0
    assert client.offline is True


def test_executor_respects_network_budget(
    monkeypatch,
    execution_environment,
):
    executor, client, output = execution_environment

    def fake_collect(http_client, offer):
        if http_client.offline:
            raise FileNotFoundError

        http_client.request_count += 1

        return parse_hotel_details(
            {
                "hotel": {
                    "id": offer.source_hotel_id,
                    "name": "Test Hotel",
                }
            }
        )

    monkeypatch.setattr(executor, "collect_hotel_details", fake_collect)

    monkeypatch.setattr(
        sys,
        "argv",
        [*sys.argv, "--live", "--max-requests", "1"],
    )

    executor.main()

    manifest = json.loads(
        (output / "enrichment_manifest.json").read_text(encoding="utf-8")
    )

    assert manifest["network_requests"] == 1
    assert manifest["available_hotels"] == 1
    assert manifest["pending_hotels"] == 1


def test_executor_saves_progress_on_failure(
    monkeypatch,
    execution_environment,
):
    executor, _, output = execution_environment

    monkeypatch.setattr(
        executor,
        "collect_hotel_details",
        Mock(side_effect=RuntimeError("Unexpected response")),
    )

    with pytest.raises(RuntimeError, match="Unexpected response"):
        executor.main()

    manifest = json.loads(
        (output / "enrichment_manifest.json").read_text(encoding="utf-8")
    )

    assert manifest["interrupted"] is True
    assert manifest["pending_hotels"] == 2
