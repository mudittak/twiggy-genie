from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import make_engine
from app.main import create_app
from app.models import ApiToken, User
from app.services import auth

SIGNUP = {"email": "Asha@Example.com", "password": "long-enough-pw", "diet": "veg",
          "allergens": ["Peanuts"], "city": "bengaluru", "budget": 500}


@pytest.fixture
def engine(tmp_path):
    return make_engine(f"sqlite:///{tmp_path / 'test.db'}")


@pytest.fixture
def client(engine):
    with TestClient(create_app(engine)) as client:
        yield client


def test_signup_saves_a_clean_profile_and_returns_a_working_token(client, engine):
    response = client.post("/api/auth/signup", json=SIGNUP)

    assert response.status_code == 201
    with Session(engine) as s:
        user = auth.user_for_token(s, response.json()["token"])
        assert (user.email, user.city, user.allergens) == ("asha@example.com", "Bengaluru", ["peanut"])


def test_password_and_token_are_never_stored_as_plain_text(client, engine):
    token = client.post("/api/auth/signup", json=SIGNUP).json()["token"]

    with Session(engine) as s:
        assert s.scalar(select(User.password_hash)).startswith("$argon2id$")
        assert s.scalar(select(ApiToken.token_hash)) != token


def test_login_works_and_wrong_details_look_the_same(client):
    client.post("/api/auth/signup", json=SIGNUP)
    good = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "long-enough-pw"})
    wrong_password = client.post("/api/auth/login", json={"email": "asha@example.com", "password": "nope-nope"})
    unknown_email = client.post("/api/auth/login", json={"email": "who@example.com", "password": "nope-nope"})

    assert good.status_code == 200 and good.json()["token"]
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_same_email_cannot_sign_up_twice(client):
    client.post("/api/auth/signup", json=SIGNUP)
    again = client.post("/api/auth/signup", json=SIGNUP | {"email": "asha@example.com"})

    assert again.status_code == 409


@pytest.mark.parametrize("change", [
    {"allergens": ["peanutz"]},
    {"diet": "vegan"},
    {"city": "Jaipur"},
    {"password": "short"},
    {"email": "not-an-email"},
    {"budget": 0},
    {"allergen": ["peanut"]},  # typo in the field name
])
def test_bad_signup_is_rejected(client, engine, change):
    assert client.post("/api/auth/signup", json=SIGNUP | change).status_code == 422
    with Session(engine) as s:
        assert s.scalar(select(User)) is None


@pytest.mark.parametrize("missing", ["diet", "allergens", "city"])
def test_safety_fields_have_no_default(client, missing):
    body = {k: v for k, v in SIGNUP.items() if k != missing}

    assert client.post("/api/auth/signup", json=body).status_code == 422


def test_expired_or_made_up_token_finds_no_user(client, engine):
    token = client.post("/api/auth/signup", json=SIGNUP).json()["token"]

    with Session(engine) as s:
        assert auth.user_for_token(s, "made-up") is None
        s.scalar(select(ApiToken)).expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        s.commit()
        assert auth.user_for_token(s, token) is None
