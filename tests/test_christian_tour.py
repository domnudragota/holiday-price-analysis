# daca pica unu din astea ori crapa requestu, ori avem regresie in logica parserului

import pytest

from holiday_scraper.sources.christian_tour import (
    parse_airlines,
    parse_offer,
    parse_offers,
    parse_rating,
    parse_stars,
)


@pytest.mark.parametrize(
    "label,count",
    [
        ("din 192 evaluari", 192),
        ("din 6 evaluări", 6),
        ("din 1 evaluare", 1),
    ],
)
def test_parse_rating(label, count):
    fragment = f"<p>{label}</p><p>9.0</p>"

    assert parse_rating(fragment) == (9.0, count)


def test_missing_rating():
    assert parse_rating(None) == (None, None)


def test_invalid_rating():
    assert parse_rating("<p>15.0</p>") == (None, None)


def test_parse_stars():
    fragment = '<svg><use href="/sprite.svg#star-rating"/></svg>' * 5

    assert parse_stars(fragment) == 5


def test_missing_stars():
    assert parse_stars(None) is None


def test_multiple_airlines():
    fragment = """
        <div data-airline-logo>
            <img alt="Corendon Airlines">
        </div>
        <div data-airline-logo>
            <img alt="Turkish Airlines">
        </div>
        <div data-airline-logo>
            <img alt="Corendon Airlines">
        </div>
    """

    assert parse_airlines(fragment) == [
        "Corendon Airlines",
        "Turkish Airlines",
    ]


def test_missing_airlines():
    assert parse_airlines(None) is None


def test_missing_offer_fields():
    offer = parse_offer({"hotel_id": 123})

    assert offer.source_hotel_id == "123"
    assert offer.price_per_person is None
    assert offer.stars is None
    assert offer.transfer is None


def test_price_mapping():
    offer = parse_offer(
        {
            "price": {
                "selling": 643.5,
                "marketing": 904.5,
                "discount": 29,
                "currency": "EUR",
            },
            "gtm": {"price": 1287},
        }
    )

    assert offer.price_per_person == 643.5
    assert offer.original_price == 904.5
    assert offer.discount_pct == 29
    assert offer.currency == "EUR"
    assert offer.reported_package_total == 1287


def test_empty_offers():
    assert parse_offers({"data": []}) == []


def test_invalid_response():
    with pytest.raises(ValueError):
        parse_offers({})
