"""Talk to /mcp the way Claude Desktop or Inspector would: a real server, the official client."""

import threading
import time

import anyio
import httpx
import httpx2
import pytest
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy.orm import Session

from app.db import make_engine
from app.main import create_app
from tests.test_catalog import dish, restaurant

REQUIRED = {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
            "preview_order", "place_order", "track_order", "cancel_order"}


@pytest.fixture
def url(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    server = uvicorn.Server(uvicorn.Config(create_app(engine), port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    with Session(engine) as s:
        s.add(restaurant("R001"))
        s.flush()
        s.add_all([dish("D0001", price=250), dish("D0002", allergens=["peanut"])])
        s.commit()
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join()


def new_token(url):
    body = {"diet": "veg", "allergens": ["peanut"], "city": "Pune"}
    return httpx.post(f"{url}/api/eval/token", json=body).json()["token"]


def run(url, token, steps):
    """Open one MCP connection and run `steps(call, client)` in it."""
    async def main():
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http:
            async with Client(streamable_http_client(f"{url}/mcp", http_client=http)) as client:
                async def call(name, **arguments):
                    return await client.call_tool(name, arguments)
                await steps(call, client)
    anyio.run(main)


def error_of(result):
    assert result.is_error, result
    return result.content[0].text


def test_all_contract_tools_exist_with_typed_schemas(url):
    async def steps(call, client):
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert REQUIRED <= set(tools)
        assert all(t.output_schema and t.description for t in tools.values())
        assert tools["place_order"].input_schema["required"] == ["confirmation_id"]
        assert "ctx" not in tools["add_to_cart"].input_schema["properties"]

    run(url, new_token(url), steps)


def test_full_order_over_mcp(url):
    async def steps(call, client):
        found = (await call("search_restaurants")).structured_content["restaurants"]
        assert [d["dish_id"] for d in found[0]["top_dishes"]] == ["D0001"]
        assert len((await call("get_menu", restaurant_id="R001")).structured_content["dishes"]) == 2

        await call("add_to_cart", dish_id="D0001")
        await call("update_cart_item", dish_id="D0001", quantity=2)
        assert (await call("view_cart")).structured_content["total"] == 500

        assert "Invalid confirmation id" in error_of(await call("place_order", confirmation_id="made-up"))
        preview = (await call("preview_order")).structured_content
        placed = (await call("place_order", confirmation_id=preview["confirmation_id"])).structured_content
        assert placed["status"] == "PLACED"
        assert "already used" in error_of(await call("place_order", confirmation_id=preview["confirmation_id"]))

        order_id = placed["order_id"]
        assert (await call("track_order", order_id=order_id)).structured_content["total"] == 500
        assert (await call("cancel_order", order_id=order_id)).structured_content["status"] == "CANCELLED"

    run(url, new_token(url), steps)


def test_guardrails_hold_over_mcp(url):
    async def steps(call, client):
        assert "contains peanut" in error_of(await call("add_to_cart", dish_id="D0002"))
        assert (await call("view_cart")).structured_content["items"] == []

    run(url, new_token(url), steps)


def test_each_token_has_its_own_cart(url):
    first, second = new_token(url), new_token(url)

    async def add(call, client):
        await call("add_to_cart", dish_id="D0001")

    async def look(call, client):
        assert (await call("view_cart")).structured_content["items"] == []

    run(url, first, add)
    run(url, second, look)


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer made-up"}])
def test_mcp_rejects_a_missing_or_wrong_token(url, headers):
    response = httpx.post(f"{url}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers=headers)

    assert response.status_code == 401
