"""Cart rules. REST and (later) MCP both call these, so neither can skip a check."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import CartItem, Dish, Restaurant, User
from app.services import catalog, profile
from app.services.safety import dish_block_reasons

MAX_QUANTITY = 20


class CartError(Exception):
    """The request breaks a rule. The message is safe to show to the user."""


def _lock_user(session: Session, user: User) -> None:
    # Two cart changes at the same moment must take turns, or each could pass the
    # one-restaurant check before seeing the other. (Postgres locks the row; SQLite ignores this.)
    session.execute(select(User.id).where(User.id == user.id).with_for_update())


def _rows(session: Session, user: User) -> list[tuple[CartItem, Dish]]:
    query = (select(CartItem, Dish).join(Dish, Dish.id == CartItem.dish_id)
             .where(CartItem.user_id == user.id).order_by(Dish.id))
    return [tuple(row) for row in session.execute(query)]


def _check_can_have(session: Session, user: User, dish: Dish) -> None:
    reason = catalog.unavailable_reason(session.get(Restaurant, dish.restaurant_id), user)
    if reason:
        raise CartError(reason)
    reasons = dish_block_reasons(dish, user)
    if reasons:
        raise CartError(f"Cannot add {dish.name}: {', '.join(reasons)}.")


def add_item(session: Session, user: User, dish_id: str, quantity: int = 1) -> None:
    """Add to what is already there."""
    _lock_user(session, user)
    dish = session.get(Dish, dish_id)
    if dish is None:
        raise catalog.NotFound(f"No dish {dish_id}.")
    _check_can_have(session, user, dish)

    if any(other.restaurant_id != dish.restaurant_id for _, other in _rows(session, user)):
        raise CartError("Your cart has dishes from another restaurant. Clear the cart first.")

    item = session.get(CartItem, (user.id, dish_id))
    total = quantity + (item.quantity if item else 0)
    if not 1 <= total <= MAX_QUANTITY:
        raise CartError(f"Quantity must be between 1 and {MAX_QUANTITY}.")
    if item:
        item.quantity = total
    else:
        session.add(CartItem(user_id=user.id, dish_id=dish_id, quantity=total))


def set_quantity(session: Session, user: User, dish_id: str, quantity: int) -> None:
    """Replace the quantity; 0 removes the dish."""
    _lock_user(session, user)
    item = session.get(CartItem, (user.id, dish_id))
    if item is None:
        raise catalog.NotFound(f"{dish_id} is not in your cart.")
    if quantity == 0:
        session.delete(item)
        return
    if not 1 <= quantity <= MAX_QUANTITY:
        raise CartError(f"Quantity must be between 0 and {MAX_QUANTITY}.")
    _check_can_have(session, user, session.get(Dish, dish_id))  # profile may have changed
    item.quantity = quantity


def clear(session: Session, user: User) -> None:
    session.execute(delete(CartItem).where(CartItem.user_id == user.id))


def view(session: Session, user: User) -> dict:
    """The cart, re-checked against today's profile and restaurant status."""
    session.flush()  # include changes made just before this call
    rows = _rows(session, user)
    result = {"restaurant_id": None, "restaurant_name": None, "items": [], "total": 0,
              "eta_minutes": None, "budget": user.budget, "over_budget": False, "problems": []}
    if not rows:
        return result

    restaurant = session.get(Restaurant, rows[0][1].restaurant_id)
    for item, dish in rows:
        reasons = dish_block_reasons(dish, user)
        result["items"].append({"dish_id": dish.id, "name": dish.name, "quantity": item.quantity,
                                "price": dish.price, "line_total": dish.price * item.quantity,
                                "blocked_reasons": reasons})
        result["problems"] += [f"{dish.name}: {reason}" for reason in reasons]

    unavailable = catalog.unavailable_reason(restaurant, user)
    if unavailable:
        result["problems"].append(unavailable)
    else:
        here = profile.delivery_location(session, user)
        travel = catalog.travel_minutes((restaurant.lat, restaurant.lng), here)
        result["eta_minutes"] = max(dish.prep_minutes for _, dish in rows) + travel

    total = sum(line["line_total"] for line in result["items"])
    result.update(restaurant_id=restaurant.id, restaurant_name=restaurant.name, total=total,
                  over_budget=user.budget is not None and total > user.budget)
    return result
