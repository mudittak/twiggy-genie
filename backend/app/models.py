"""Tables, written as Python classes. One class = one table, one attribute = one column."""

from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Restaurant(Base):
    __tablename__ = "restaurants"
    __table_args__ = (CheckConstraint("price_band BETWEEN 1 AND 4"),)

    id: Mapped[str] = mapped_column(String(8), primary_key=True)  # "R001", kept from the dataset
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    cuisine: Mapped[str]
    description: Mapped[str]  # untrusted text: some rows contain prompt injections
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]  # "10:00-23:00"; "18:00-02:00" crosses midnight
    is_open: Mapped[bool]
    price_band: Mapped[int]


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("veg_type IN ('veg', 'egg', 'nonveg')"),
        CheckConstraint("spice_level BETWEEN 0 AND 5"),
        CheckConstraint("price > 0"),
    )

    id: Mapped[str] = mapped_column(String(8), primary_key=True)  # "D0001"
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str]
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]] = mapped_column(JSON)  # e.g. ["dairy", "peanut"]
    price: Mapped[int]  # whole rupees
    prep_minutes: Mapped[int]
    rating: Mapped[float]


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("diet IN ('veg', 'jain', 'eggetarian', 'nonveg')"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Empty for test users made by the eval-token endpoint: they have no login.
    email: Mapped[str | None] = mapped_column(unique=True)
    password_hash: Mapped[str | None]

    diet: Mapped[str]
    allergens: Mapped[list[str]] = mapped_column(JSON)
    city: Mapped[str]
    budget: Mapped[int | None]  # default budget in rupees
    address: Mapped[str | None]
    lat: Mapped[float | None]
    lng: Mapped[float | None]


class ApiToken(Base):
    __tablename__ = "api_tokens"

    # Only the SHA-256 of the token is stored: a leaked table cannot be used to log in.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CartItem(Base):
    """A user's cart is simply their rows here. One row per dish."""

    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 20"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]


class Confirmation(Base):
    """Proof that a user was shown one exact cart. place_order needs a live, unused one."""

    __tablename__ = "confirmations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # random, cannot be guessed
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    cart_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    # unique: even if two requests raced, one confirmation can never make two orders
    confirmation_id: Mapped[str] = mapped_column(String(64), unique=True)
    items: Mapped[list[dict]] = mapped_column(JSON)  # copy of names and prices at order time
    total: Mapped[int]
    eta_minutes: Mapped[int]
    prep_minutes: Mapped[int]
    address: Mapped[str | None]
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
