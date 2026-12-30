from holiday_scraper.models import AmenityGroup, HotelDetails


class HotelRedirect(ValueError):
    def __init__(self, redirect: str):
        self.redirect = redirect
        super().__init__(f"Hotel redirected to: {redirect}")


def parse_hotel_details(payload: dict) -> HotelDetails:
    if not isinstance(payload, dict):
        raise ValueError("Invalid Christian Tour hotel response")

    redirect = payload.get("redirect")

    if set(payload) == {"redirect"} and isinstance(redirect, str) and redirect.strip():
        raise HotelRedirect(redirect)

    hotel = payload.get("hotel")

    if not isinstance(hotel, dict) or hotel.get("id") is None:
        raise ValueError("Invalid Christian Tour hotel response")

    coordinates = hotel.get("coordinates") or {}
    rating = hotel.get("rating") or {}
    policies = hotel.get("policies") or {}

    groups = hotel.get("amenity_groups")
    reviews = hotel.get("review_categories")

    score = rating.get("score")

    return HotelDetails(
        agency="christian-tour",
        source_hotel_id=str(hotel["id"]),
        hotel_name=hotel.get("name"),
        address=hotel.get("address"),
        latitude=coordinates.get("latitude"),
        longitude=coordinates.get("longitude"),
        stars=hotel.get("classification"),
        rating=(float(str(score).replace(",", ".")) if score is not None else None),
        review_count=rating.get("count"),
        review_categories={review["label"]: review["score"] for review in reviews}
        if reviews is not None
        else None,
        amenity_groups=[
            AmenityGroup(
                name=group["name"],
                amenities=group["amenities"],
            )
            for group in groups
        ]
        if groups is not None
        else None,
        pets_allowed=policies.get("pets_allowed"),
        smoking_allowed=policies.get("smoking_allowed"),
        checkin_from=policies.get("checkin_from"),
        checkout_to=policies.get("checkout_to"),
    )
