import json

import pytest

from holiday_scraper.sources.christian_tour import (
    parse_destination_config,
    parse_destinations,
)


def test_discover_destinations():
    html = """
        <a href="/sejur-oferte-vacante/turcia-tr/antalya-3714">
            Antalya
        </a>
        <a href="/sejur-oferte-vacante/grecia-gr/creta-1367">
            Creta
        </a>
    """

    destinations = parse_destinations(html)

    assert len(destinations) == 2
    assert {d.source_destination_id for d in destinations} == {"3714", "1367"}


def test_duplicate_destinations():
    html = """
        <a href="/sejur-oferte-vacante/turcia-tr/antalya-3714">
            Antalya
        </a>
        <a href="/sejur-oferte-vacante/turcia-tr/antalya-3714?ref=test">
            Antalya
        </a>
    """

    destinations = parse_destinations(html)

    assert len(destinations) == 1
    assert "?" not in destinations[0].url


def test_same_name_different_ids():
    html = """
        <a href="/sejur-oferte-vacante/grecia-gr/zakynthos-204165">
            Zakynthos
        </a>
        <a href="/sejur-oferte-vacante/grecia-gr/zakynthos-86189">
            Zakynthos
        </a>
    """

    assert len(parse_destinations(html)) == 2


def test_ignore_external_links():
    html = """
        <a href="https://example.com/sejur-oferte-vacante/turcia-tr/antalya-3714">
            Antalya
        </a>
    """

    assert parse_destinations(html) == []


def test_ignore_invalid_paths():
    html = """
        <a href="/sejur-oferte-vacante/turcia-tr">
            Turcia
        </a>
        <a href="/contact">
            Contact
        </a>
    """

    assert parse_destinations(html) == []


@pytest.mark.parametrize("destination_type", ["region", "city"])
def test_destination_config(destination_type):
    html = f"""
        <div data-component="packages-results"
             data-props='{{
                 "mode": "popular",
                 "criteria": {{
                     "destinationId": 3714,
                     "destinationType": "{destination_type}",
                     "listName": "Packages popular hotels"
                 }},
                 "destinationName": "Antalya"
             }}'>
        </div>
    """

    config = parse_destination_config(html, expected_id="3714")

    assert config.destination_id == "3714"
    assert config.destination_type == destination_type
    assert config.destination_name == "Antalya"
    assert config.mode == "popular"


def test_missing_destination_config():
    with pytest.raises(ValueError):
        parse_destination_config("<html></html>", expected_id="3714")


def test_parse_react_island_destination_config():
    html = """
    <div
        data-react-island="packages-results"
        data-props="{
            &quot;mode&quot;: &quot;popular&quot;,
            &quot;criteria&quot;: {
                &quot;destinationId&quot;: 3714,
                &quot;destinationType&quot;: &quot;region&quot;,
                &quot;listName&quot;: &quot;Packages popular hotels&quot;
            },
            &quot;destinationName&quot;: &quot;Antalya&quot;
        }"
    ></div>
    """

    config = parse_destination_config(html, expected_id="3714")

    assert config.destination_id == "3714"
    assert config.destination_type == "region"
    assert config.destination_name == "Antalya"
    assert config.mode == "popular"
    assert config.list_name == "Packages popular hotels"


def test_parse_embedded_destination_config():
    envelope = {
        "data": [{"hotel_id": 84946}],
        "meta": {
            "pagination": {
                "page": 1,
                "size": 50,
                "total_pages": 10,
                "total_results": 1110,
            }
        },
    }

    payload = {
        "component": "Packages/StaticListing",
        "url": "/sejur-oferte-vacante/grecia-gr/creta-1367",
        "props": {
            "results": {
                "mode": "popular",
                "criteria": {
                    "destinationId": 1367,
                    "destinationType": "region",
                    "listName": "Packages popular hotels",
                },
                "destinationName": "Creta",
                "initial": {
                    "envelope": envelope,
                },
            }
        },
    }

    html = f'<script type="application/json" data-page>{json.dumps(payload)}</script>'

    config = parse_destination_config(
        html,
        expected_id="1367",
    )

    assert config.destination_id == "1367"
    assert config.destination_name == "Creta"
    assert config.initial_payload == envelope
