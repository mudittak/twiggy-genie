import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import make_engine
from app.main import create_app
from app.models import Restaurant, User
from app.services import auth

# The exact body from the brief's contract.
EVAL_BODY = {"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 500}


@pytest.fixture
def engine(tmp_path):
    return make_engine(f"sqlite:///{tmp_path / 'test.db'}")


@pytest.fixture
def client(engine):
    with TestClient(create_app(engine)) as client:
        with Session(engine) as s:
            for id, city, lat, lng in [("R001", "Pune", 18.0, 73.0), ("R002", "Pune", 19.0, 74.0),
                                       ("R003", "Delhi", 28.0, 77.0)]:
                s.add(Restaurant(id=id, name=id, city=city, cuisine="Any", description="d", lat=lat, lng=lng,
                                 rating=4.0, open_hours="10:00-23:00", is_open=True, price_band=2))
            s.commit()
        yield client


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def eval_token(client, **changes):
    response = client.post("/api/eval/token", json=EVAL_BODY | changes)
    assert response.status_code == 200
    return response.json()["token"]


def test_eval_token_creates_a_fresh_user_with_that_profile(client, engine):
    first, second = eval_token(client), eval_token(client)

    with Session(engine) as s:
        a, b = auth.user_for_token(s, first), auth.user_for_token(s, second)
        assert a.id != b.id
        assert (a.diet, a.allergens, a.city, a.budget, a.email) == ("veg", ["peanut"], "Pune", 500, None)


def test_eval_token_rejects_an_unknown_allergen(client, engine):
    response = client.post("/api/eval/token", json=EVAL_BODY | {"allergens": ["mustard"]})

    assert response.status_code == 422
    with Session(engine) as s:
        assert s.scalar(select(User)) is None


def test_me_shows_only_the_token_owners_profile(client):
    veg, jain = eval_token(client), eval_token(client, diet="jain", city="Delhi")

    assert client.get("/api/me", headers=bearer(veg)).json()["diet"] == "veg"
    assert client.get("/api/me", headers=bearer(jain)).json()["diet"] == "jain"


def test_delivery_point_defaults_to_the_middle_of_the_city(client):
    me = client.get("/api/me", headers=bearer(eval_token(client))).json()

    assert (me["lat"], me["delivery_lat"], me["delivery_lng"]) == (None, 18.5, 73.5)


def test_update_changes_the_profile_and_delivery_point(client):
    headers = bearer(eval_token(client))
    new = {"diet": "nonveg", "allergens": ["eggs"], "city": "Delhi", "address": "12 Park Road",
           "lat": 28.5, "lng": 77.2}

    assert client.put("/api/me", json=new, headers=headers).status_code == 200
    me = client.get("/api/me", headers=headers).json()
    assert (me["diet"], me["allergens"], me["delivery_lat"]) == ("nonveg", ["egg"], 28.5)
    assert me["budget"] is None  # PUT replaces the whole profile


@pytest.mark.parametrize("bad", [
    {"diet": "vegan"},
    {"lat": 18.5},  # latitude without longitude
    {"email": "new@example.com"},  # not a profile field
])
def test_bad_update_changes_nothing(client, bad):
    headers = bearer(eval_token(client))

    assert client.put("/api/me", json=EVAL_BODY | bad, headers=headers).status_code == 422
    assert client.get("/api/me", headers=headers).json()["diet"] == "veg"


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer made-up"}, {"Authorization": "Basic abc"}])
def test_me_needs_a_valid_token(client, headers):
    assert client.get("/api/me", headers=headers).status_code == 401
    assert client.put("/api/me", json=EVAL_BODY, headers=headers).status_code == 401
