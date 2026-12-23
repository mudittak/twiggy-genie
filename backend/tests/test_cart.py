import pytest
from sqlalchemy.orm import Session

from app.models import Restaurant
from tests.test_catalog import client, login  # noqa: F401  same data: R001 open, R002 closed, R003 Delhi


def add(client, headers, dish_id, quantity=1):
    return client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": quantity}, headers=headers)


def cart(client, headers):
    return client.get("/api/cart", headers=headers).json()


def test_add_view_and_total(client):
    me = login(client, budget=600)
    assert add(client, me, "D0001").status_code == 200
    response = add(client, me, "D0001")  # adding again increases the quantity

    body = response.json()
    assert body == cart(client, me)
    assert (body["restaurant_id"], body["total"], body["over_budget"]) == ("R001", 500, False)
    assert body["items"][0]["quantity"] == 2 and body["eta_minutes"] == 10


def test_over_budget_is_flagged_not_blocked(client):
    me = login(client, budget=300)
    assert add(client, me, "D0001", 2).json()["over_budget"] is True


@pytest.mark.parametrize("dish_id,word", [
    ("D0002", "contains peanut"),
    ("D0003", "not allowed on a veg diet"),
    ("D0004", "closed"),
    ("D0005", "Delhi"),
])
def test_unsafe_or_unavailable_dishes_cannot_be_added(client, dish_id, word):
    me = login(client)
    response = add(client, me, dish_id)

    assert response.status_code == 409 and word in response.json()["detail"]
    assert cart(client, me)["items"] == []


def test_one_restaurant_per_cart_until_cleared(client):
    me = login(client)
    add(client, me, "D0001")

    assert add(client, me, "D0006").status_code == 409
    assert client.delete("/api/cart", headers=me).json()["items"] == []
    assert add(client, me, "D0006").status_code == 200


def test_change_quantity_and_remove(client):
    me = login(client)
    add(client, me, "D0001")

    put = lambda q: client.put("/api/cart/items/D0001", json={"quantity": q}, headers=me)
    assert put(3).json()["items"][0]["quantity"] == 3
    assert put(0).json()["items"] == []
    assert put(1).status_code == 404  # no longer in the cart


def test_quantity_limits(client):
    me = login(client)

    assert add(client, me, "D0001", 0).status_code == 422
    assert add(client, me, "D0001", 21).status_code == 422
    add(client, me, "D0001", 15)
    assert add(client, me, "D0001", 6).status_code == 409  # 15 + 6 is over 20
    assert cart(client, me)["items"][0]["quantity"] == 15


def test_carts_are_private(client):
    first, second = login(client), login(client)
    add(client, first, "D0001")

    assert cart(client, second)["items"] == []
    assert client.put("/api/cart/items/D0001", json={"quantity": 5}, headers=second).status_code == 404


def test_cart_is_rechecked_when_the_profile_changes(client):
    me = login(client, allergens=[])
    add(client, me, "D0002")  # peanut is fine for now
    client.put("/api/me", json={"diet": "veg", "allergens": ["peanut"], "city": "Pune"}, headers=me)

    assert cart(client, me)["problems"] == ["Peanut Chikki: contains peanut"]
    assert client.put("/api/cart/items/D0002", json={"quantity": 2}, headers=me).status_code == 409


def test_cart_reports_a_restaurant_that_closed_later(client):
    me = login(client)
    add(client, me, "D0001")
    with Session(client.app.state.engine) as s:
        s.get(Restaurant, "R001").is_open = False
        s.commit()

    body = cart(client, me)
    assert body["problems"] == ["This restaurant is closed."] and body["eta_minutes"] is None


def test_unknown_dish_and_missing_token(client):
    assert add(client, login(client), "D9999").status_code == 404
    assert client.get("/api/cart").status_code == 401
