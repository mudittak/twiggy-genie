import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base, make_engine, normalize_url
from app.models import Dish, Restaurant


@pytest.fixture
def session():
    """A fresh, empty in-memory database for every test."""
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s
    engine.dispose()


def restaurant(**changes):
    values = dict(id="R001", name="Test Kitchen", city="Pune", cuisine="South Indian",
                  description="Fresh food.", lat=18.52, lng=73.85, rating=4.5,
                  open_hours="10:00-23:00", is_open=True, price_band=2)
    return Restaurant(**(values | changes))


def dish(**changes):
    values = dict(id="D0001", restaurant_id="R001", name="Dosa", veg_type="veg",
                  jain_friendly=False, spice_level=3, allergens=["dairy"], price=120,
                  prep_minutes=10, rating=4.1)
    return Dish(**(values | changes))


def test_saved_dish_keeps_its_id_and_allergen_list(session):
    session.add(restaurant())
    session.flush()  # send the restaurant first: the dish's foreign key needs it
    session.add(dish(allergens=["dairy", "peanut"]))
    session.commit()
    session.expire_all()  # force a real read from the database

    assert session.get(Dish, "D0001").allergens == ["dairy", "peanut"]


@pytest.mark.parametrize("bad", [
    {"veg_type": "vegan"},
    {"spice_level": 9},
    {"price": 0},
    {"restaurant_id": "R999"},  # no such restaurant
])
def test_database_rejects_bad_dish(session, bad):
    session.add(restaurant())
    session.commit()
    session.add(dish(**bad))

    with pytest.raises(IntegrityError):
        session.commit()


def test_neon_url_uses_psycopg3_driver():
    assert normalize_url("postgresql://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_url("postgresql+psycopg2://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_url("sqlite://") == "sqlite://"
