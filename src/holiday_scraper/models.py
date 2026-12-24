from dataclasses import dataclass
from typing import Any

# note, astea sunt sugestii / recomandari de fielduri, nu trb sa le includem pe toate, d'aia
# am si pus None la toate :P


@dataclass
class HolidayOffer:
    # cine ne da oferta, agentia, hotelu, etc
    agency: str
    source_hotel_id: str | None
    offer_url: str | None
    source_list_id: str | None

    # destinatia
    country: str | None
    region: str | None
    city: str | None
    breadcrumb: list[str] | None

    # hotelu
    hotel_name: str | None
    stars: int | None
    rating: float | None
    review_count: int | None
    # etichete puse de la agentie ("Family, "Private Label", "Recommended")
    badges: list[dict[str, Any]] | None

    # cum arata sejuru
    departure_date: str | None
    return_date: str | None
    nights: int | None
    adults: int | None
    children: int | None

    # cazare
    meal: str | None
    rooms: list[str] | None

    # cum ajungi acolo
    transport: str | None
    transport_label: str | None
    departure_airport: str | None
    arrival_airport: str | None
    airlines: list[str] | None
    transfer: bool | None

    # pret
    price_per_person: float | None
    original_price: float | None
    discount_pct: float | None
    currency: str | None
    reported_package_total: float | None

    # e valabil ?
    recommended: bool | None
    available: bool | None
    availability_label: str | None

    # same thing dar pentru destinatii, ca sa putem face comparatii intre agentii si hoteluri


@dataclass
class Destination:
    agency: str
    source_destination_id: str
    country_slug: str
    destination_slug: str
    url: str


@dataclass
class AmenityGroup:
    name: str
    amenities: list[str]


@dataclass
class HotelDetails:
    agency: str
    source_hotel_id: str
    hotel_name: str | None

    # locatie
    address: str | None
    latitude: float | None
    longitude: float | None

    # clasificare si rating
    stars: int | None
    rating: float | None
    review_count: int | None
    review_categories: dict[str, float] | None

    # Ffacilitati si servicii
    amenity_groups: list[AmenityGroup] | None

    # reguli si restrictii
    pets_allowed: bool | None
    smoking_allowed: bool | None
    checkin_from: str | None
    checkout_to: str | None
