from unittest.mock import Mock

import pytest

from holiday_scraper.sources.christian_tour import (
    DestinationConfig,
    parse_offer,
)
from holiday_scraper.sources.christian_tour.collection import (
    build_hotel_request,
    collect_hotel_details,
    collect_offers,
)


@pytest.fixture
def client():
    client = Mock()
    client.offline = True

    return client


@pytest.fixture
def config():
    return DestinationConfig(
        destination_id="3714",
        destination_type="region",
        destination_name="Antalya",
        mode="popular",
        list_name="Packages popular hotels",
    )


@pytest.fixture
def offer():
    return parse_offer(
        {
            "hotel_id": 15560,
            "url": (
                "/sejur-oferte-vacante/turcia-tr/"
                "side-167674/sunis-elita-beach-resort-spa-15560"
                "/cautare?ref=test"
            ),
        }
    )


def make_page(hotel_ids, total_pages):
    return {
        "data": [{"hotel_id": hotel_id} for hotel_id in hotel_ids],
        "meta": {
            "pagination": {
                "total_pages": total_pages,
            },
        },
    }


def test_pagination(client, config):
    client.get_json.side_effect = [
        make_page([1, 2], total_pages=2),
        make_page([3, 4], total_pages=2),
    ]

    offers = collect_offers(
        client,
        config,
        max_pages=10,
        max_offers=50,
    )

    assert len(offers) == 4
    assert client.get_json.call_count == 2

    calls = client.get_json.call_args_list

    assert calls[0].kwargs["params"]["page"] == 1
    assert calls[1].kwargs["params"]["page"] == 2


def test_max_pages(client, config):
    client.get_json.return_value = make_page([1, 2], total_pages=10)

    offers = collect_offers(client, config, max_pages=1)

    assert len(offers) == 2
    client.get_json.assert_called_once()


def test_max_offers(client, config):
    client.get_json.return_value = make_page([1, 2, 3], total_pages=10)

    offers = collect_offers(
        client,
        config,
        max_pages=10,
        max_offers=2,
    )

    assert len(offers) == 2
    client.get_json.assert_called_once()


def test_build_hotel_request(offer):
    endpoint, params = build_hotel_request(offer)

    assert endpoint.endswith("/packages/15560/page")
    assert params["destination_id"] == "167674"
    assert params["static"] == 1
    assert params["search"] == ""
    assert "/cautare" not in params["path"]
    assert "?" not in params["url"]


def test_collect_hotel(client, offer):
    client.get_json.return_value = {
        "hotel": {
            "id": 15560,
            "name": "Test Hotel",
        },
    }

    hotel = collect_hotel_details(client, offer)

    assert hotel.source_hotel_id == "15560"
    assert hotel.hotel_name == "Test Hotel"
    client.get_json.assert_called_once()


def test_hotel_id_mismatch(client, offer):
    client.get_json.return_value = {"hotel": {"id": 999}}

    with pytest.raises(ValueError):
        collect_hotel_details(client, offer)


def test_collection_permission_error(client, config, offer):
    client.offline = False
    client.get_json.side_effect = PermissionError("Source not enabled")

    with pytest.raises(PermissionError):
        collect_offers(client, config)

    with pytest.raises(PermissionError):
        collect_hotel_details(client, offer)

    assert client.get_json.call_count == 2


def test_collect_embedded_offers(client, config):
    config.initial_payload = make_page(
        [1, 2, 3],
        total_pages=10,
    )

    offers = collect_offers(
        client,
        config,
        max_pages=1,
        max_offers=2,
    )

    assert len(offers) == 2

    client.get_json.assert_not_called()


def test_embedded_pagination_not_supported(client, config):
    config.initial_payload = make_page(
        [1, 2, 3],
        total_pages=10,
    )

    with pytest.raises(ValueError, match="supports one page"):
        collect_offers(client, config, max_pages=2)

    client.get_json.assert_not_called()


def test_select_hotels_from_api(client, config):
    client.get_json.return_value = make_page(
        [1, 2, 3, 4, 5],
        total_pages=1,
    )

    offers = collect_offers(
        client,
        config,
        max_offers=2,
        hotel_ids={"3", "5"},
    )

    assert [offer.source_hotel_id for offer in offers] == ["3", "5"]

    client.get_json.assert_called_once()


def test_select_hotels_from_embedded(client, config):
    config.initial_payload = make_page(
        [1, 2, 3, 4, 5],
        total_pages=1,
    )

    offers = collect_offers(
        client,
        config,
        max_offers=2,
        hotel_ids={"2", "5"},
    )

    assert [offer.source_hotel_id for offer in offers] == ["2", "5"]

    client.get_json.assert_not_called()


def test_selected_hotel_on_later_page(client, config):
    client.get_json.side_effect = [
        make_page([1, 2], total_pages=2),
        make_page([3, 4], total_pages=2),
    ]

    offers = collect_offers(
        client,
        config,
        max_pages=2,
        max_offers=1,
        hotel_ids={"4"},
    )

    assert len(offers) == 1
    assert offers[0].source_hotel_id == "4"
    assert client.get_json.call_count == 2
