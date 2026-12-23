from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dish, Order, Restaurant
from app.services import orders
from tests.test_cart import add, cart
from tests.test_catalog import client, login  # noqa: F401


def preview(client, headers, **body):
    return client.post("/api/orders/preview", json=body, headers=headers)


def place(client, headers, confirmation_id, **extra):
    return client.post("/api/orders", json={"confirmation_id": confirmation_id} | extra, headers=headers)


def ready(client, quantity=1, **profile):
    """A user with a dish in the cart and a fresh confirmation id."""
    me = login(client, **profile)
    add(client, me, "D0001", quantity)
    return me, preview(client, me).json()["confirmation_id"]


def order_count(client):
    with Session(client.app.state.engine) as s:
        return len(s.scalars(select(Order)).all())


def later(monkeypatch, **delta):
    real = orders.now()
    monkeypatch.setattr(orders, "now", lambda: real + timedelta(**delta))


def refused(response, word):
    assert response.status_code == 409 and word in response.json()["detail"], response.text


def test_preview_then_place_makes_one_order_and_empties_the_cart(client):
    me, confirmation = ready(client, quantity=2)

    order = place(client, me, confirmation).json()

    assert (order["status"], order["total"], order["restaurant_id"]) == ("PLACED", 500, "R001")
    assert cart(client, me)["items"] == [] and order_count(client) == 1


@pytest.mark.parametrize("body", [{}, {"confirmation_id": ""}, {"confirmation_id": "made-up"}])
def test_no_valid_id_no_order(client, body):
    me, _ = ready(client)

    assert client.post("/api/orders", json=body, headers=me).status_code in (409, 422)
    assert order_count(client) == 0


def test_an_id_works_only_once(client):
    me, confirmation = ready(client)
    place(client, me, confirmation)
    add(client, me, "D0001")  # even with the same cart again

    refused(place(client, me, confirmation), "already used")
    assert order_count(client) == 1


def test_an_id_expires(client, monkeypatch):
    me, confirmation = ready(client)
    later(monkeypatch, minutes=10, seconds=1)

    refused(place(client, me, confirmation), "expired")
    assert order_count(client) == 0


def test_another_users_id_is_useless(client):
    _, their_id = ready(client)
    me, _ = ready(client)

    refused(place(client, me, their_id), "Invalid")


def test_changing_the_cart_or_address_cancels_the_preview(client):
    me, confirmation = ready(client)
    add(client, me, "D0001")
    refused(place(client, me, confirmation), "changed")

    confirmation = preview(client, me).json()["confirmation_id"]
    client.put("/api/me", json={"diet": "veg", "allergens": ["peanut"], "city": "Pune",
                                "address": "somewhere else"}, headers=me)
    refused(place(client, me, confirmation), "changed")
    assert order_count(client) == 0


def test_only_the_newest_preview_counts(client):
    me, old = ready(client)
    preview(client, me)

    refused(place(client, me, old), "Invalid")


@pytest.mark.parametrize("change,word", [("allergen", "contains dairy"), ("closed", "closed")])
def test_safety_is_checked_again_when_placing(client, change, word):
    me, confirmation = ready(client)
    with Session(client.app.state.engine) as s:
        if change == "allergen":  # the dish data changes after the preview
            s.get(Dish, "D0001").allergens = ["dairy"]
        else:
            s.get(Restaurant, "R001").is_open = False
        s.commit()
    if change == "allergen":
        client.put("/api/me", json={"diet": "veg", "allergens": ["dairy"], "city": "Pune",
                                    "lat": 18.5, "lng": 73.85}, headers=me)

    refused(place(client, me, confirmation), word)
    assert order_count(client) == 0


def test_large_order_needs_a_second_yes(client):
    me, confirmation = ready(client, quantity=9)  # 9 x 250 = 2250
    assert preview(client, me).json()["needs_large_order_confirmation"] is True
    confirmation = preview(client, me).json()["confirmation_id"]

    refused(place(client, me, confirmation), "confirm_large")
    assert order_count(client) == 0
    assert place(client, me, confirmation, confirm_large=True).status_code == 201


def test_preview_warns_about_the_limit_for_this_request(client):
    me = login(client, budget=1000)
    add(client, me, "D0001")

    assert preview(client, me).json()["over_budget"] is False
    assert preview(client, me, max_total=200).json()["over_budget"] is True


def test_empty_cart_cannot_be_previewed(client):
    refused(preview(client, login(client)), "empty")


@pytest.mark.parametrize("minutes,status", [
    (0, "PLACED"), (1, "ACCEPTED"), (2, "PREPARING"), (10, "OUT_FOR_DELIVERY"), (11, "DELIVERED"),
])
def test_status_follows_the_clock(client, monkeypatch, minutes, status):
    me, confirmation = ready(client)  # prep 10 minutes, no travel
    order_id = place(client, me, confirmation).json()["order_id"]
    later(monkeypatch, minutes=minutes, seconds=1)

    assert client.get(f"/api/orders/{order_id}", headers=me).json()["status"] == status


def test_cancel_early_but_not_once_preparing(client, monkeypatch):
    me, confirmation = ready(client)
    first = place(client, me, confirmation).json()["order_id"]
    assert client.post(f"/api/orders/{first}/cancel", headers=me).json()["status"] == "CANCELLED"

    add(client, me, "D0001")
    second = place(client, me, preview(client, me).json()["confirmation_id"]).json()["order_id"]
    later(monkeypatch, minutes=3)
    refused(client.post(f"/api/orders/{second}/cancel", headers=me), "PREPARING")


def test_orders_are_private(client):
    me, confirmation = ready(client)
    order_id = place(client, me, confirmation).json()["order_id"]
    other = login(client)

    assert client.get(f"/api/orders/{order_id}", headers=other).status_code == 404
    assert client.post(f"/api/orders/{order_id}/cancel", headers=other).status_code == 404
    assert client.get("/api/orders", headers=other).json() == []
    assert len(client.get("/api/orders", headers=me).json()) == 1
