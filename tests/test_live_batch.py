import csv
import json
from unittest.mock import Mock

import pytest

import holiday_scraper.cli as cli
import holiday_scraper.pipeline as pipeline
from holiday_scraper.models import Destination

BATCH_ARGS = [
    "collect",
    "--source",
    "christian-tour",
    "--live-batch",
    "--destination",
    "100",
    "--destination",
    "200",
    "--max-destinations",
    "2",
    "--max-pages",
    "1",
    "--max-offers",
    "80",
    "--max-offers-per-destination",
    "40",
    "--max-requests",
    "4",
    "--delay",
    "3",
]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            ["--max-pages", "2"],
            "Live batch allows exactly one page per destination",
        ),
        (
            ["--max-offers", "161"],
            "Live batch allows at most 160 offers",
        ),
        (
            ["--max-offers-per-destination", "41"],
            "Live batch requires at most 40 offers per destination",
        ),
        (
            ["--max-requests", "9"],
            "Live batch allows at most 8 requests",
        ),
        (
            ["--delay", "2"],
            "Live batch requires a delay of at least 3 seconds",
        ),
        (
            ["--enrich"],
            "Live batch does not support hotel selection or enrichment",
        ),
        (
            ["--max-destinations", "3"],
            "Live batch destination count must match selected destinations",
        ),
        (
            [
                "--destination",
                "300",
                "--destination",
                "400",
                "--destination",
                "500",
            ],
            "Live batch requires 1 to 4 explicit destinations",
        ),
    ],
)
def test_live_batch_limits(
    arguments,
    message,
    capsys,
    monkeypatch,
):
    client_factory = Mock()
    monkeypatch.setattr(cli, "HttpClient", client_factory)

    with pytest.raises(SystemExit) as error:
        cli.main([*BATCH_ARGS, *arguments])

    assert error.value.code == 2
    assert message in capsys.readouterr().err
    client_factory.assert_not_called()


def test_live_batch_uses_shared_http_client(
    tmp_path,
    monkeypatch,
):
    catalog = tmp_path / "destinations.csv"

    with catalog.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "agency",
                "source_destination_id",
                "country_slug",
                "destination_slug",
                "url",
            ],
        )

        writer.writeheader()

        for destination_id in ("100", "200"):
            writer.writerow(
                {
                    "agency": "christian-tour",
                    "source_destination_id": destination_id,
                    "country_slug": "grecia-gr",
                    "destination_slug": f"test-{destination_id}",
                    "url": (
                        "https://christiantour.ro/"
                        f"sejur-oferte-vacante/grecia-gr/test-{destination_id}"
                    ),
                }
            )

    client = Mock()
    client.request_count = 0
    client.cache_hits = 0
    client.max_requests = 4
    client.access_log = []

    client_factory = Mock(return_value=client)
    collector = Mock()

    monkeypatch.setattr(cli, "HttpClient", client_factory)
    monkeypatch.setattr(cli, "run_collection", collector)

    cli.main(
        [
            *BATCH_ARGS,
            "--catalog",
            str(catalog),
            "--output-dir",
            str(tmp_path),
        ]
    )

    client_factory.assert_called_once()

    client_args = client_factory.call_args.kwargs
    assert client_args["offline"] is False
    assert client_args["max_requests"] == 4
    assert client_args["delay"] == 3
    assert client_args["allowed_origins"] == {"https://christiantour.ro"}

    collector.assert_called_once()

    collection_args = collector.call_args.kwargs
    assert collection_args["client"] is client
    assert len(collection_args["destinations"]) == 2
    assert collection_args["max_offers"] == 80
    assert collection_args["max_offers_per_destination"] == 40
    assert collection_args["enrich"] is False

    manifest = json.loads(
        (tmp_path / "collection_manifest.json").read_text(encoding="utf-8")
    )

    assert manifest["collection_mode"] == "live-batch"
    assert manifest["live"] is True

    client.close.assert_called_once()


def test_collection_respects_per_destination_and_global_limits(
    tmp_path,
    monkeypatch,
):
    destinations = [
        Destination(
            agency="christian-tour",
            source_destination_id=str(i),
            country_slug="grecia-gr",
            destination_slug=f"test-{i}",
            url=f"https://christiantour.ro/test-{i}",
        )
        for i in range(3)
    ]

    source = Mock()
    client = Mock()
    exporter = Mock()

    source.collect_offers.side_effect = lambda *args, **kwargs: [
        object() for _ in range(kwargs["max_offers"])
    ]

    monkeypatch.setattr(pipeline, "export_results", exporter)

    pipeline.run_collection(
        source=source,
        client=client,
        destinations=destinations,
        output_dir=tmp_path,
        max_pages=1,
        max_offers=5,
        max_offers_per_destination=2,
        enrich=False,
    )

    limits = [
        call.kwargs["max_offers"] for call in source.collect_offers.call_args_list
    ]

    assert limits == [2, 2, 1]

    offers, hotels, _ = exporter.call_args.args

    assert len(offers) == 5
    assert hotels == []

    source.collect_hotel_details.assert_not_called()
