import json
import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from holiday_scraper.models import Destination

from .constants import BASE_URL

DESTINATION_PATTERN = re.compile(r"^/sejur-oferte-vacante/([^/]+)/([^/]+)-(\d+)/?$")


@dataclass
class DestinationConfig:
    destination_id: str
    destination_type: str
    destination_name: str | None
    mode: str
    list_name: str
    initial_payload: dict | None = None


def parse_destinations(html: str) -> list[Destination]:
    soup = BeautifulSoup(html, "lxml")
    destinations = {}

    for link in soup.find_all("a", href=True):
        url = urljoin(BASE_URL, link["href"])
        parsed = urlsplit(url)

        if parsed.scheme != "https" or parsed.netloc != "christiantour.ro":
            continue

        match = DESTINATION_PATTERN.fullmatch(parsed.path)

        if not match:
            continue

        country, destination, destination_id = match.groups()

        key = (country, destination_id)

        destinations[key] = Destination(
            agency="christian-tour",
            source_destination_id=destination_id,
            country_slug=country,
            destination_slug=destination,
            url=f"{BASE_URL}{parsed.path.rstrip('/')}",
        )

    return sorted(
        destinations.values(),
        key=lambda d: (
            d.country_slug,
            d.destination_slug,
            d.source_destination_id,
        ),
    )


def build_destination_config(
    props: dict,
    expected_id: str,
    initial_payload: dict | None = None,
) -> DestinationConfig | None:
    criteria = props.get("criteria") or {}

    if str(criteria.get("destinationId")) != expected_id:
        return None

    return DestinationConfig(
        destination_id=str(criteria["destinationId"]),
        destination_type=criteria["destinationType"],
        destination_name=props.get("destinationName"),
        mode=props["mode"],
        list_name=criteria["listName"],
        initial_payload=initial_payload,
    )


def parse_destination_config(
    html: str,
    expected_id: str,
) -> DestinationConfig:
    soup = BeautifulSoup(html, "lxml")

    # New format: Inertia page with embedded offer results.
    embedded_matches = []

    for script in soup.select('script[type="application/json"][data-page]'):
        payload = json.loads(script.get_text())

        if payload.get("component") != "Packages/StaticListing":
            continue

        path = urlsplit(payload.get("url", "")).path
        match = DESTINATION_PATTERN.fullmatch(path)

        if not match or match.group(3) != expected_id:
            continue

        results = payload.get("props", {}).get("results") or {}
        initial = results.get("initial") or {}
        envelope = initial.get("envelope")

        if not isinstance(envelope, dict):
            continue

        if not isinstance(envelope.get("data"), list):
            raise ValueError("Invalid embedded offer envelope")

        config = build_destination_config(
            results,
            expected_id,
            initial_payload=envelope,
        )

        if config is not None:
            embedded_matches.append(config)

    if embedded_matches:
        if len(embedded_matches) != 1:
            raise ValueError("Multiple embedded destination configurations")

        return embedded_matches[0]

    # Existing format: component configuration for API collection.
    elements = soup.select(
        '[data-component="packages-results"][data-props], '
        '[data-react-island="packages-results"][data-props]'
    )

    matches = []

    for element in elements:
        props = json.loads(element["data-props"])

        config = build_destination_config(
            props,
            expected_id,
        )

        if config is not None:
            matches.append(config)

    if len(matches) != 1:
        raise ValueError(
            f"Expected one configuration for {expected_id}, found {len(matches)}"
        )

    return matches[0]
