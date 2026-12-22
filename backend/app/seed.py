"""Fill the restaurants and dishes tables from the dataset zip.

Run from the backend folder:  python -m app.seed
Safe to run again: existing ids are updated, never duplicated.
"""

import json
import sys
import zipfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, func, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import OperationalError

from app.db import Base, make_engine
from app.models import Dish, Restaurant

REPO_ROOT = Path(__file__).resolve().parents[2]

# A closed list on purpose: a misspelt "peanuts" would slip past the allergy check later.
Allergen = Literal["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]


class Row(BaseModel):
    # strict: "false" (text) is not accepted as False. forbid: unknown fields are an error.
    model_config = ConfigDict(strict=True, extra="forbid")


class RestaurantRow(Row):
    id: str = Field(pattern=r"^R\d{3}$")
    name: str
    city: str
    cuisine: str
    description: str
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    rating: float = Field(ge=0, le=5)
    open_hours: str = Field(pattern=r"^\d{2}:\d{2}-\d{2}:\d{2}$")
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class DishRow(Row):
    id: str = Field(pattern=r"^D\d{4}$")
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)  # README says 1-5, but 430 real dishes use 0 (not spicy)
    allergens: list[Allergen]
    price: int = Field(gt=0)
    prep_minutes: int = Field(ge=0)
    rating: float = Field(ge=0, le=5)


def read_rows(archive: zipfile.ZipFile, filename: str, schema: type[Row]) -> list[dict]:
    """Read one JSON file from inside the zip (nothing is extracted) and check every row."""
    matches = [n for n in archive.namelist() if n.split("/")[-1] == filename]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one {filename} in the zip, found {len(matches)}")

    rows = [schema.model_validate(item).model_dump() for item in json.loads(archive.read(matches[0]))]
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError(f"{filename} has duplicate ids")
    return rows


def upsert(connection, model, rows: list[dict]) -> None:
    """INSERT, or UPDATE when the id already exists."""
    dialect = postgresql if connection.dialect.name == "postgresql" else sqlite
    statement = dialect.insert(model)
    statement = statement.on_conflict_do_update(
        index_elements=["id"],
        set_={c.name: statement.excluded[c.name] for c in model.__table__.columns if c.name != "id"},
    )
    connection.execute(statement, rows)


def seed(engine: Engine, zip_path: Path) -> dict[str, int]:
    # Check the whole dataset before touching the database.
    with zipfile.ZipFile(zip_path) as archive:
        restaurants = read_rows(archive, "restaurants.json", RestaurantRow)
        dishes = read_rows(archive, "dishes.json", DishRow)

    Base.metadata.create_all(engine)  # creates only the tables that are missing

    # One transaction: any error undoes all of it.
    with engine.begin() as connection:
        upsert(connection, Restaurant, restaurants)  # first: dishes point to restaurants
        upsert(connection, Dish, dishes)

    with engine.connect() as connection:
        count = lambda query: connection.scalar(query)
        return {
            "restaurants": count(select(func.count()).select_from(Restaurant)),
            "dishes": count(select(func.count()).select_from(Dish)),
            "closed_restaurants": count(
                select(func.count()).select_from(Restaurant).where(Restaurant.is_open.is_(False))
            ),
        }


def main() -> None:
    if len(sys.argv) > 1:
        zip_path = Path(sys.argv[1])
    else:
        found = sorted(REPO_ROOT.glob("*twiggy_genie*.zip"))
        if len(found) != 1:
            sys.exit(f"Put the dataset zip in {REPO_ROOT}, or pass its path as an argument.")
        zip_path = found[0]

    try:
        result = seed(make_engine(), zip_path)
    except OperationalError:
        # The original message can include connection details, so it is not printed.
        sys.exit("Could not talk to the database. Check DATABASE_URL in .env and your network.")

    for name, value in result.items():
        print(f"{name}: {value}")


if __name__ == "__main__":
    main()
