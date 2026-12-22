"""Seed tests use a tiny made-up dataset, so the real one never has to be in the repo."""

import json
import zipfile

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import Base, make_engine
from app.models import Dish, Restaurant
from app.seed import seed

RESTAURANT = dict(id="R001", name="Test Kitchen", city="Pune", cuisine="South Indian",
                  description="Fresh food.", lat=18.52, lng=73.85, rating=4.5,
                  open_hours="10:00-23:00", is_open=False, price_band=2)
DISH = dict(id="D0001", restaurant_id="R001", name="Dosa", veg_type="veg", jain_friendly=False,
            spice_level=3, allergens=["dairy"], price=120, prep_minutes=10, rating=4.1)


@pytest.fixture
def engine():
    engine = make_engine("sqlite://")
    yield engine
    engine.dispose()


def make_zip(tmp_path, restaurants=(RESTAURANT,), dishes=(DISH,)):
    path = tmp_path / "data.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("v1/restaurants.json", json.dumps(list(restaurants)))
        archive.writestr("v1/dishes.json", json.dumps(list(dishes)))
    return path


def row_counts(engine):
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        return s.query(Restaurant).count(), s.query(Dish).count()


def test_seed_loads_rows_and_keeps_ids(engine, tmp_path):
    result = seed(engine, make_zip(tmp_path))

    assert result == {"restaurants": 1, "dishes": 1, "closed_restaurants": 1}
    with Session(engine) as s:
        assert s.get(Dish, "D0001").restaurant_id == "R001"


def test_running_twice_updates_instead_of_duplicating(engine, tmp_path):
    seed(engine, make_zip(tmp_path))
    result = seed(engine, make_zip(tmp_path, dishes=[DISH | {"price": 150}]))

    assert result["dishes"] == 1
    with Session(engine) as s:
        assert s.get(Dish, "D0001").price == 150


def test_spice_level_zero_is_allowed(engine, tmp_path):
    assert seed(engine, make_zip(tmp_path, dishes=[DISH | {"spice_level": 0}]))["dishes"] == 1


@pytest.mark.parametrize("bad", [
    {"allergens": ["peanuts"]},  # misspelt allergen
    {"veg_type": "vegan"},
    {"jain_friendly": "false"},
    {"price": -5},
])
def test_one_bad_row_saves_nothing(engine, tmp_path, bad):
    path = make_zip(tmp_path, dishes=[DISH, DISH | {"id": "D0002"} | bad])

    with pytest.raises(ValidationError):
        seed(engine, path)
    assert row_counts(engine) == (0, 0)


def test_duplicate_ids_are_rejected(engine, tmp_path):
    with pytest.raises(ValueError, match="duplicate ids"):
        seed(engine, make_zip(tmp_path, dishes=[DISH, DISH]))


def test_database_error_rolls_back_the_restaurants_too(engine, tmp_path):
    path = make_zip(tmp_path, dishes=[DISH | {"restaurant_id": "R999"}])

    with pytest.raises(IntegrityError):
        seed(engine, path)
    assert row_counts(engine) == (0, 0)
