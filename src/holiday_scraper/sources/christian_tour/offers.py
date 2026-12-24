import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from holiday_scraper.models import HolidayOffer

from .constants import BASE_URL


# rating
def parse_stars(fragment: str | None) -> int | None:
    soup = BeautifulSoup(fragment or "", "lxml")
    stars = soup.select('use[href*="#star-rating"]')

    return len(stars) if stars else None


def parse_rating(
    fragment: str | None,
) -> tuple[float | None, int | None]:
    soup = BeautifulSoup(fragment or "", "lxml")

    ratings = set()

    for paragraph in soup.find_all("p"):
        value = paragraph.get_text(strip=True)

        # regex copiat de pe net sa ne dea un number din stringu de html
        if re.fullmatch(r"\d+(?:[.,]\d+)?", value):
            rating = float(value.replace(",", "."))

            if 0 <= rating <= 10:
                ratings.add(rating)

    # lfl si aici, nu stau sa fac parser custom hand made numa ca sa imi caute cu diacritice
    # TODO: poate scrapuim si pe alte limbi, poate sunt alte informatii in plus
    reviews = re.search(
        r"din\s+(\d+)\s+(?:evaluări|evaluari|evaluare)\b",
        soup.get_text(" ", strip=True),
        flags=re.IGNORECASE,
    )

    return (
        next(iter(ratings)) if len(ratings) == 1 else None,
        int(reviews.group(1)) if reviews else None,
    )


def parse_airlines(fragment: str | None) -> list[str] | None:
    soup = BeautifulSoup(fragment or "", "lxml")

    airlines = {
        img["alt"].strip()
        for img in soup.select("[data-airline-logo] img[alt]")
        if img["alt"].strip()
    }

    return sorted(airlines) if airlines else None


def parse_region(offer: dict) -> str | None:
    gtm = offer.get("gtm") or {}
    region = gtm.get("destination_region")

    if region and region != "N/A":
        return region

    # ierarhia ofertei / destinatiei ("Turcia -> Antalya -> Side")
    # moreover, site-ul vad ca are Google Tag Manager pentru analytics, reclame, marketing (ne da un JSON
    # cu oferta, destinatia, nopti, etc)
    breadcrumb = offer.get("breadcrumb") or []

    if (
        len(breadcrumb) == 3
        and breadcrumb[0] == gtm.get("destination_city")
        and breadcrumb[-1] == gtm.get("destination_country")
    ):
        return breadcrumb[1]

    return None


def parse_offer(offer: dict) -> HolidayOffer:
    gtm = offer.get("gtm") or {}
    price = offer.get("price") or {}
    html = offer.get("html") or {}
    transport = offer.get("transport") or {}
    availability = offer.get("availability") or {}

    rating, review_count = parse_rating(html.get("rating"))

    hotel_id = offer.get("hotel_id")
    url = offer.get("url")

    # teoretic dataclass ar trb sa tipizeze toate astea, adica sa nu ne batem capu cu ce type arunca
    return HolidayOffer(
        agency="christian-tour",
        source_hotel_id=str(hotel_id) if hotel_id is not None else None,
        offer_url=urljoin(BASE_URL, url) if url else None,
        source_list_id=gtm.get("item_list_id"),
        country=gtm.get("destination_country"),
        region=parse_region(offer),
        city=gtm.get("destination_city"),
        breadcrumb=offer.get("breadcrumb"),
        hotel_name=offer.get("name"),
        stars=parse_stars(html.get("classification")),
        rating=rating,
        review_count=review_count,
        badges=offer.get("badges"),
        departure_date=gtm.get("start_date"),
        return_date=gtm.get("end_date"),
        nights=gtm.get("num_nights"),
        adults=gtm.get("num_adults"),
        children=gtm.get("num_children"),
        meal=offer.get("meal_name"),
        rooms=offer.get("rooms"),
        transport=transport.get("kind"),
        transport_label=transport.get("label"),
        departure_airport=gtm.get("origin_airport"),
        arrival_airport=gtm.get("destination_airport"),
        airlines=parse_airlines(html.get("transport")),
        transfer=offer.get("has_transfer"),
        price_per_person=price.get("selling"),
        original_price=price.get("marketing"),
        discount_pct=price.get("discount"),
        currency=price.get("currency"),
        reported_package_total=gtm.get("price"),
        recommended=offer.get("is_recommended"),
        available=availability.get("ok"),
        availability_label=availability.get("text"),
    )


def parse_offers(payload: dict) -> list[HolidayOffer]:
    if not isinstance(payload.get("data"), list):
        raise ValueError("Invalid Christian Tour response")

    return [parse_offer(offer) for offer in payload["data"]]
