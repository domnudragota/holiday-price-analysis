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


# asta indexeaza o destinatie de pe site, gen "Antalya"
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


def parse_destination_config(
    html: str,
    expected_id: str,
) -> DestinationConfig:
    soup = BeautifulSoup(html, "lxml")

    elements = soup.select(
        '[data-component="packages-results"][data-props], '
        '[data-react-island="packages-results"][data-props]'
    )

    matches = []

    for element in elements:
        props = json.loads(element["data-props"])
        criteria = props.get("criteria") or {}

        if str(criteria.get("destinationId")) != expected_id:
            continue

        matches.append(
            DestinationConfig(
                destination_id=str(criteria["destinationId"]),
                destination_type=criteria["destinationType"],
                destination_name=props.get("destinationName"),
                mode=props["mode"],
                list_name=criteria["listName"],
            )
        )

    if len(matches) != 1:
        raise ValueError(
            f"Expected one configuration for {expected_id}, found {len(matches)}"
        )

    return matches[0]
