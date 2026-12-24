import re
from urllib.parse import urlsplit

from holiday_scraper.http import HttpClient
from holiday_scraper.models import Destination, HolidayOffer, HotelDetails

from .constants import BASE_URL, DESTINATIONS_URL, POPULAR_OFFERS_URL
from .destinations import (
    DestinationConfig,
    parse_destination_config,
    parse_destinations,
)
from .hotels import parse_hotel_details
from .offers import parse_offers


def discover_destinations(
    client: HttpClient,
) -> list[Destination]:
    html = client.get_html(DESTINATIONS_URL)

    return parse_destinations(html)


def resolve_destination(
    client: HttpClient,
    destination: Destination,
) -> DestinationConfig:
    html = client.get_html(destination.url)

    return parse_destination_config(
        html,
        expected_id=destination.source_destination_id,
    )


def collect_offers(
    client: HttpClient,
    config: DestinationConfig,
    max_pages: int = 1,
    max_offers: int = 50,
) -> list[HolidayOffer]:
    if config.mode != "popular":
        raise ValueError(f"Unsupported mode: {config.mode}")

    if max_pages < 1 or max_offers < 1:
        raise ValueError("Collection limits must be positive")

    if not client.offline:
        raise PermissionError("Live Christian Tour API collection is not enabled")

    offers = []

    for page in range(1, max_pages + 1):
        params = {
            "destination_id": config.destination_id,
            "destination_type": config.destination_type,
            "list_name": config.list_name,
            "page": page,
            "size": 50,
            "sort_by": "recommended",
            "sort_direction": "desc",
        }

        payload = client.get_json(
            POPULAR_OFFERS_URL,
            params=params,
        )

        page_offers = parse_offers(payload)

        remaining = max_offers - len(offers)
        offers.extend(page_offers[:remaining])

        pagination = payload["meta"]["pagination"]
        total_pages = pagination["total_pages"]

        if not page_offers or page >= total_pages or len(offers) >= max_offers:
            break

    return offers


HOTEL_PATH_PATTERN = re.compile(
    r"^/sejur-oferte-vacante/"
    r"[^/]+/[^/]+-(\d+)/[^/]+-(\d+)$"
)


def build_hotel_request(offer: HolidayOffer) -> tuple[str, dict]:
    if not offer.offer_url:
        raise ValueError("Missing hotel URL")

    parsed = urlsplit(offer.offer_url)

    if parsed.scheme != "https" or parsed.netloc != "christiantour.ro":
        raise ValueError("Invalid hotel domain")

    path = parsed.path.rstrip("/").removesuffix("/cautare")

    match = HOTEL_PATH_PATTERN.fullmatch(path)

    if not match:
        raise ValueError(f"Invalid hotel path: {path}")

    destination_id, hotel_id = match.groups()

    if hotel_id != offer.source_hotel_id:
        raise ValueError("Hotel ID mismatch")

    endpoint = f"{BASE_URL}/api/v1/packages/{hotel_id}/page"

    params = {
        "destination_id": destination_id,
        "static": 1,
        "path": path,
        "search": "",
        "url": f"{BASE_URL}{path}",
    }

    return endpoint, params


def collect_hotel_details(
    client: HttpClient,
    offer: HolidayOffer,
) -> HotelDetails:
    if not client.offline:
        raise PermissionError("Live Christian Tour API collection is not enabled")

    endpoint, params = build_hotel_request(offer)

    payload = client.get_json(endpoint, params=params)
    hotel = parse_hotel_details(payload)

    if hotel.source_hotel_id != offer.source_hotel_id:
        raise ValueError("Unexpected hotel in response")

    return hotel
