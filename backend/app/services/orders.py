"""Preview, place, track and cancel. An order can only come from a confirmed preview."""

import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Confirmation, Dish, Order, User
from app.services import cart, catalog, profile
from app.services.cart import CartError

CONFIRMATION_LIFETIME = timedelta(minutes=10)
LARGE_ORDER = 2000  # rupees; above this the user must confirm a second time
CANCELLABLE = ("PLACED", "ACCEPTED")


def now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(moment: datetime) -> datetime:
    # SQLite forgets the timezone; everything we store is UTC.
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _cart_hash(user: User, view: dict) -> str:
    """A fingerprint of exactly what the user was shown. Any change gives a different value."""
    shown = [view["restaurant_id"],
             [[line["dish_id"], line["quantity"], line["price"]] for line in view["items"]],
             user.address, user.lat, user.lng, user.city]
    return hashlib.sha256(json.dumps(shown).encode()).hexdigest()


def _orderable_cart(session: Session, user: User) -> dict:
    view = cart.view(session, user)  # re-checks diet, allergens and restaurant status
    if not view["items"]:
        raise CartError("Your cart is empty.")
    if view["problems"]:
        raise CartError("Cannot order: " + "; ".join(view["problems"]))
    return view


def preview(session: Session, user: User, max_total: int | None = None) -> dict:
    """Show the cart and issue a confirmation id. max_total is a limit the user asked for
    this time; without it the profile budget is used. Both only warn."""
    cart._lock_user(session, user)
    view = _orderable_cart(session, user)

    # Only the newest preview counts.
    session.execute(delete(Confirmation).where(Confirmation.user_id == user.id,
                                               Confirmation.used_at.is_(None)))
    confirmation = Confirmation(id=secrets.token_urlsafe(24), user_id=user.id,
                                cart_hash=_cart_hash(user, view),
                                expires_at=now() + CONFIRMATION_LIFETIME)
    session.add(confirmation)

    limit = max_total if max_total is not None else user.budget
    return view | {
        "budget": limit,
        "over_budget": limit is not None and view["total"] > limit,
        "needs_large_order_confirmation": view["total"] > LARGE_ORDER,
        "delivery_address": user.address,
        "confirmation_id": confirmation.id,
        "expires_at": confirmation.expires_at.isoformat(),
    }


def place(session: Session, user: User, confirmation_id: str, confirm_large: bool = False) -> dict:
    cart._lock_user(session, user)
    confirmation = session.get(Confirmation, confirmation_id, populate_existing=True)
    # Someone else's id gets the same answer as a made-up one.
    if confirmation is None or confirmation.user_id != user.id:
        raise CartError("Invalid confirmation id. Call preview_order first.")
    if confirmation.used_at is not None:
        raise CartError("This confirmation id was already used.")
    if _utc(confirmation.expires_at) <= now():
        raise CartError("This confirmation id has expired. Preview the order again.")

    view = _orderable_cart(session, user)
    if _cart_hash(user, view) != confirmation.cart_hash:
        raise CartError("The cart changed after the preview. Preview the order again.")
    if view["total"] > LARGE_ORDER and not confirm_large:
        raise CartError(f"The total is Rs {view['total']}, above Rs {LARGE_ORDER}. "
                        "Ask the user to confirm again, then send confirm_large=true.")

    lines = [{k: line[k] for k in ("dish_id", "name", "quantity", "price", "line_total")}
             for line in view["items"]]
    longest_prep = _longest_prep(session, lines)
    order = Order(user_id=user.id, restaurant_id=view["restaurant_id"], confirmation_id=confirmation.id,
                  items=lines, total=view["total"], eta_minutes=view["eta_minutes"], prep_minutes=longest_prep,
                  address=user.address, placed_at=now())
    session.add(order)
    confirmation.used_at = now()
    cart.clear(session, user)
    session.flush()  # assigns order.id
    return describe(session, order)


def _longest_prep(session: Session, lines: list[dict]) -> int:
    return max(session.get(Dish, line["dish_id"]).prep_minutes for line in lines)


def status_of(order: Order) -> str:
    """The simulator. Status is worked out from the clock, so nothing has to run in the
    background and a sleeping server loses nothing. SIM_SPEED=10 makes a demo 10x faster."""
    if order.cancelled_at is not None:
        return "CANCELLED"
    minutes = (now() - _utc(order.placed_at)).total_seconds() / 60 * float(os.getenv("SIM_SPEED", "1"))
    out_at = max(order.prep_minutes, 3)
    if minutes >= max(order.eta_minutes, out_at + 1):
        return "DELIVERED"
    if minutes >= out_at:
        return "OUT_FOR_DELIVERY"
    if minutes >= 2:
        return "PREPARING"
    if minutes >= 1:
        return "ACCEPTED"
    return "PLACED"


def describe(session: Session, order: Order) -> dict:
    return {"order_id": order.id, "status": status_of(order), "restaurant_id": order.restaurant_id,
            "items": order.items, "total": order.total, "eta_minutes": order.eta_minutes,
            "delivery_address": order.address, "placed_at": _utc(order.placed_at).isoformat()}


def _own_order(session: Session, user: User, order_id: int) -> Order:
    order = session.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise catalog.NotFound(f"No order {order_id}.")
    return order


def track(session: Session, user: User, order_id: int) -> dict:
    return describe(session, _own_order(session, user, order_id))


def history(session: Session, user: User) -> list[dict]:
    query = select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())
    return [describe(session, order) for order in session.scalars(query)]


def cancel(session: Session, user: User, order_id: int) -> dict:
    cart._lock_user(session, user)
    order = _own_order(session, user, order_id)
    status = status_of(order)
    if status not in CANCELLABLE:
        raise CartError(f"An order that is {status} cannot be cancelled.")
    order.cancelled_at = now()
    return describe(session, order)
