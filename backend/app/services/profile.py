"""Business rules for a user's profile."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Restaurant, User


def delivery_location(session: Session, user: User) -> tuple[float, float] | None:
    """The point we deliver to: the user's own, else the middle of their city's restaurants."""
    if user.lat is not None and user.lng is not None:
        return user.lat, user.lng
    lat, lng = session.execute(
        select(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).where(Restaurant.city == user.city)
    ).one()
    return None if lat is None else (lat, lng)  # None only if the database is not seeded


def update_profile(user: User, fields: dict) -> None:
    for name, value in fields.items():
        setattr(user, name, value)
