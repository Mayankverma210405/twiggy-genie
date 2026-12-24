import os
import asyncio

from contextlib import asynccontextmanager

import httpx

from mcp import ClientSession

from mcp.client.streamable_http import (
    streamable_http_client
)


BASE = {
    "local": "http://127.0.0.1:8001",
    "production": "https://twiggy-genie-omega-gules.vercel.app"
}[os.getenv("TWIGGY_TARGET", "local")]

URL = BASE + "/mcp"


# Establish an authenticated MCP connection
@asynccontextmanager
async def connect(token):

    headers = {
        "Authorization": "Bearer " + token
    }

    async with httpx.AsyncClient(
        headers=headers,
        trust_env=False
    ) as client:

        async with streamable_http_client(
            URL,
            http_client=client
        ) as (read, write, _):

            async with ClientSession(
                read,
                write
            ) as session:

                await session.initialize()

                yield session


async def main():

    print("========== MCP INTEGRATION TEST ==========")

    profile = {
        "city": "Bengaluru",
        "diet": "veg",
        "allergens": ["gluten"],
        "budget": 500
    }

    async with httpx.AsyncClient(
        base_url=BASE,
        trust_env=False
    ) as api:

        # Missing bearer token
        response = await api.post("/mcp")

        assert response.status_code == 401

        print("PASS: Missing token rejected")

        # Invalid bearer token
        response = await api.post(
            "/mcp",
            headers={
                "Authorization": "Bearer invalid"
            }
        )

        assert response.status_code == 401

        print("PASS: Invalid token rejected")

        # Create two independent customers
        tokens = []

        for _ in range(2):

            response = await api.post(
                "/api/eval/token",
                json=profile
            )

            response.raise_for_status()

            tokens.append(
                response.json()["token"]
            )

    async with (
        connect(tokens[0]) as a,
        connect(tokens[1]) as b
    ):

        # Discover MCP tools
        tools = {
            tool.name: tool
            for tool in (await a.list_tools()).tools
        }

        print("Available tools:", list(tools))

        for name in ("view_cart", "add_to_cart"):

            assert tools[name].inputSchema
            assert tools[name].outputSchema

        print("PASS: Tool discovery and schemas")

        add = {
            "dish_id": "D0001",
            "quantity": 1,
            "expected_version": 0
        }

        # Non-vegetarian dish and gluten-containing dish
        for dish, reason in [
            ("D0002", "DIET"),
            ("D0003", "ALLERGEN")
        ]:

            result = await a.call_tool(
                "add_to_cart",
                dict(add, dish_id=dish)
            )

            assert result.isError, result.content

            assert reason in result.content[0].text, result.content

            print("PASS:", reason, "guardrail")

        # Attempt to forge the dish price
        forged = await a.call_tool(
            "add_to_cart",
            dict(add, price=1)
        )

        assert forged.isError

        print("PASS: Forged price rejected")

        # Add a valid dish
        result = await a.call_tool(
            "add_to_cart",
            add
        )

        assert not result.isError, result.content

        assert result.structuredContent["total"] == 343

        print("PASS: Valid dish added")

        # Replay an outdated cart modification
        result = await a.call_tool(
            "add_to_cart",
            add
        )

        assert result.isError

        assert "STALE_CART" in result.content[0].text

        print("PASS: Duplicate modification rejected")

        # Exceed the customer's budget
        result = await a.call_tool(
            "add_to_cart",
            dict(add, expected_version=1)
        )

        assert result.isError, result.content

        assert "BUDGET" in result.content[0].text

        print("PASS: Budget guardrail")

        # Read both customers' carts concurrently
        first, second = await asyncio.gather(
            a.call_tool("view_cart", {}),
            b.call_tool("view_cart", {})
        )

        assert not first.isError
        assert not second.isError

        cart_a = first.structuredContent
        cart_b = second.structuredContent

        assert cart_a["version"] == 1
        assert cart_a["items"][0]["quantity"] == 1
        assert cart_a["total"] == 343

        assert cart_b == {
            "version": 0,
            "items": [],
            "total": 0
        }

        print("PASS: Concurrent user isolation")

        print()
        print("ALL MCP INTEGRATION CHECKS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
