"""Restaurant search and menus. Restaurant descriptions are never returned: they are
untrusted text, and text that never reaches the language model cannot instruct it."""

from math import asin, ceil, cos, radians, sin, sqrt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dish, Restaurant, User
from app.services import profile
from app.services.safety import dish_block_reasons

SPEED_KMH = 20  # assumed average delivery speed in city traffic


class NotFound(Exception):
    pass


def travel_minutes(start: tuple[float, float], end: tuple[float, float]) -> int:
    """Straight-line (haversine) distance turned into minutes. Real roads are longer."""
    lat1, lng1, lat2, lng2 = map(radians, (*start, *end))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    km = 2 * 6371 * asin(sqrt(a))
    return ceil(km / SPEED_KMH * 60)


def dish_info(dish: Dish) -> dict:
    return {"dish_id": dish.id, "name": dish.name, "price": dish.price, "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly, "spice_level": dish.spice_level,
            "allergens": dish.allergens, "rating": dish.rating}


def unavailable_reason(restaurant: Restaurant, user: User) -> str | None:
    """Why this user cannot order from this restaurant, or None if they can."""
    if not restaurant.is_open:
        return "This restaurant is closed."
    if restaurant.city != user.city:
        return f"This restaurant is in {restaurant.city}; you are in {user.city}."
    return None


def search_restaurants(session: Session, user: User, *, cuisine: str | None = None,
                       dish: str | None = None, veg_only: bool = False, max_price: int | None = None,
                       min_spice: int | None = None, min_rating: float | None = None,
                       max_eta: int | None = None, limit: int = 10) -> list[dict]:
    """Open restaurants in the user's city that have at least one dish this user can eat
    and that passes every filter."""
    query = (select(Restaurant, Dish)
             .join(Dish, Dish.restaurant_id == Restaurant.id)
             .where(Restaurant.city == user.city, Restaurant.is_open.is_(True)))
    if cuisine:
        query = query.where(Restaurant.cuisine.icontains(cuisine, autoescape=True))
    if min_rating is not None:
        query = query.where(Restaurant.rating >= min_rating)
    if dish:
        query = query.where(Dish.name.icontains(dish, autoescape=True))
    if veg_only:
        query = query.where(Dish.veg_type == "veg")
    if max_price is not None:
        query = query.where(Dish.price <= max_price)
    if min_spice is not None:
        query = query.where(Dish.spice_level >= min_spice)

    here = profile.delivery_location(session, user)
    found: dict[str, tuple[Restaurant, list]] = {}
    for restaurant, item in session.execute(query):
        if dish_block_reasons(item, user):
            continue
        eta = item.prep_minutes + travel_minutes((restaurant.lat, restaurant.lng), here)
        if max_eta is not None and eta > max_eta:
            continue
        found.setdefault(restaurant.id, (restaurant, []))[1].append((item, eta))

    results = []
    for restaurant, matches in found.values():
        matches.sort(key=lambda m: (-m[0].rating, m[0].price, m[0].id))
        results.append({
            "restaurant_id": restaurant.id, "name": restaurant.name, "cuisine": restaurant.cuisine,
            "rating": restaurant.rating, "price_band": restaurant.price_band,
            "eta_minutes": min(eta for _, eta in matches),
            "matching_dishes": len(matches),
            "top_dishes": [dish_info(item) | {"eta_minutes": eta} for item, eta in matches[:3]],
        })
    results.sort(key=lambda r: (-r["rating"], r["eta_minutes"], r["restaurant_id"]))
    return results[:limit]


def get_menu(session: Session, user: User, restaurant_id: str) -> dict:
    """The full menu. Unsafe dishes are listed but marked, so the reason can be explained."""
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise NotFound(f"No restaurant {restaurant_id}.")

    unavailable = unavailable_reason(restaurant, user)
    here = profile.delivery_location(session, user)
    travel = None if unavailable else travel_minutes((restaurant.lat, restaurant.lng), here)
    dishes = session.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id))
    menu = []
    for item in dishes:
        reasons = dish_block_reasons(item, user)
        menu.append(dish_info(item) | {
            "eta_minutes": None if travel is None else item.prep_minutes + travel,
            "allowed": not reasons, "blocked_reasons": reasons,
        })
    return {"restaurant_id": restaurant.id, "name": restaurant.name, "cuisine": restaurant.cuisine,
            "rating": restaurant.rating, "can_order": unavailable is None,
            "unavailable_reason": unavailable, "dishes": menu}
