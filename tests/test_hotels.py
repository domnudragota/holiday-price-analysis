import pytest

from holiday_scraper.sources.christian_tour import (
    parse_hotel_details,
)
from holiday_scraper.sources.christian_tour.hotels import HotelRedirect


def test_hotel_amenities():
    hotel = parse_hotel_details(
        {
            "hotel": {
                "id": 15560,
                "amenity_groups": [
                    {
                        "name": "General",
                        "amenities": ["Piscină în aer liber", "Spa"],
                    },
                    {
                        "name": "Facilitati camere",
                        "amenities": ["Aer condiționat"],
                    },
                ],
            },
        }
    )

    assert hotel.source_hotel_id == "15560"
    assert len(hotel.amenity_groups) == 2
    assert hotel.amenity_groups[0].amenities == [
        "Piscină în aer liber",
        "Spa",
    ]


def test_hotel_ratings():
    hotel = parse_hotel_details(
        {
            "hotel": {
                "id": 15560,
                "rating": {
                    "score": "8,0",
                    "count": 6,
                },
                "review_categories": [
                    {"label": "Confort", "score": 7.5},
                ],
            },
        }
    )

    assert hotel.rating == 8.0
    assert hotel.review_count == 6
    assert hotel.review_categories == {"Confort": 7.5}


def test_missing_hotel_details():
    hotel = parse_hotel_details({"hotel": {"id": 123}})

    assert hotel.amenity_groups is None
    assert hotel.review_categories is None
    assert hotel.rating is None
    assert hotel.pets_allowed is None


def test_empty_amenity_groups():
    hotel = parse_hotel_details(
        {
            "hotel": {
                "id": 123,
                "amenity_groups": [],
            },
        }
    )

    assert hotel.amenity_groups == []


def test_hotel_policies():
    hotel = parse_hotel_details(
        {
            "hotel": {
                "id": 123,
                "policies": {
                    "pets_allowed": False,
                    "smoking_allowed": True,
                    "checkin_from": "14:00",
                },
            },
        }
    )

    assert hotel.pets_allowed is False
    assert hotel.smoking_allowed is True
    assert hotel.checkin_from == "14:00"


def test_invalid_hotel_response():
    with pytest.raises(ValueError):
        parse_hotel_details({})


def test_parse_hotel_redirect():
    redirect = "/sejur-oferte-vacante/turcia-tr/alanya-12345/example-hotel-54321"

    with pytest.raises(HotelRedirect) as error:
        parse_hotel_details({"redirect": redirect})

    assert error.value.redirect == redirect
