import asyncio

from uuid import uuid4

import httpx

from scripts.smoke_mcp import BASE, connect


# Execute a tool that should succeed
async def ok(session, name, **args):

    result = await session.call_tool(name, args)

    assert not result.isError, (name, result.content)

    assert result.structuredContent is not None, name

    return result.structuredContent


# Execute a tool that should reject the request
async def blocked(session, name, reason=None, **args):

    result = await session.call_tool(name, args)

    assert result.isError, f"{name} unexpectedly succeeded"

    if reason:

        assert reason in result.content[0].text, (
            name,
            result.content
        )


async def main():

    print("========== MCP ORDER TESTS ==========")

    profile = {
        "city": "Bengaluru",
        "diet": "veg",
        "allergens": [],
        "budget": 3000
    }

    tokens = []

    # Create two independent evaluation customers
    async with httpx.AsyncClient(
        base_url=BASE,
        trust_env=False
    ) as api:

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

        tools = {
            t.name: t
            for t in (await a.list_tools()).tools
        }

        for name in (
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order"
        ):

            assert tools[name].inputSchema
            assert tools[name].outputSchema

        print("Tools:", sorted(tools))

        print("PASS: Order tool discovery")

        # Attempt placement without confirmation
        await blocked(a, "place_order")

        print("PASS: Missing confirmation rejected")

        # Attempt placement with an invented UUID
        await blocked(
            a,
            "place_order",
            "INVALID_CONFIRMATION",
            confirmation_id=str(uuid4())
        )

        print("PASS: Fake confirmation rejected")

        # Create a valid cart
        await ok(
            a,
            "add_to_cart",
            dish_id="D0001",
            expected_version=0
        )

        # Generate an order preview
        quote = await ok(
            a,
            "preview_order",
            expected_version=1
        )

        assert quote["total"] == 343

        assert not quote["requires_second_confirmation"]

        print("PASS: Order preview generated")

        approval = {
            "confirmation_id": quote["confirmation_id"]
        }

        # Customer B attempts to use customer A's confirmation
        await blocked(
            b,
            "place_order",
            "INVALID_CONFIRMATION",
            **approval
        )

        print("PASS: Confirmation ownership enforced")

        # Customer A places the order
        order = await ok(
            a,
            "place_order",
            **approval
        )

        assert order["status"] == "PLACED"

        assert order["total"] == 343

        print("PASS: Valid order placed")

        # Replay the same confirmation
        await blocked(
            a,
            "place_order",
            "CONFIRMATION_USED",
            **approval
        )

        print("PASS: Order replay blocked")

        # Cart must be empty after placement
        cart = await ok(a, "view_cart")

        assert cart["items"] == []

        print("PASS: Cart cleared after placement")

        ref = {
            "order_id": order["order_id"]
        }

        # Customer B cannot track or cancel A's order
        for name in ("track_order", "cancel_order"):

            await blocked(
                b,
                name,
                "ORDER_NOT_FOUND",
                **ref
            )

        print("PASS: Order ownership enforced")

        tracked = await ok(
            a,
            "track_order",
            **ref
        )

        assert tracked["can_cancel"]

        print("PASS: Order tracking")

        cancelled = await ok(
            a,
            "cancel_order",
            **ref
        )

        assert cancelled["status"] == "CANCELLED"

        tracked = await ok(
            a,
            "track_order",
            **ref
        )

        assert tracked["status"] == "CANCELLED"

        print("PASS: Order cancellation")

        # Create an order worth 1715 rupees
        await ok(
            b,
            "add_to_cart",
            dish_id="D0001",
            quantity=5,
            expected_version=0
        )

        old = await ok(
            b,
            "preview_order",
            expected_version=1
        )

        # Change the cart after previewing
        await ok(
            b,
            "add_to_cart",
            dish_id="D0001",
            expected_version=1
        )

        # The original preview must now be invalid
        await blocked(
            b,
            "place_order",
            "STALE_CART",
            confirmation_id=old["confirmation_id"]
        )

        print("PASS: Stale preview rejected")

        # Six dishes at 343 rupees each
        quote = await ok(
            b,
            "preview_order",
            expected_version=2
        )

        assert quote["total"] == 2058

        assert quote["requires_second_confirmation"]

        print("PASS: High-value order detected")

        approval = {
            "confirmation_id": quote["confirmation_id"]
        }

        first = await ok(
            b,
            "place_order",
            **approval
        )

        assert first["status"] == "SECOND_CONFIRMATION_REQUIRED"

        assert not first.get("order_id")

        cart = await ok(b, "view_cart")

        assert cart["total"] == 2058

        print("PASS: Second confirmation required")

        # Attempt using a fake second confirmation
        await blocked(
            b,
            "place_order",
            "INVALID_SECOND_CONFIRMATION",
            **approval,
            second_confirmation_id=str(uuid4())
        )

        print("PASS: Fake second confirmation rejected")

        approval["second_confirmation_id"] = (
            first["second_confirmation_id"]
        )

        final = await ok(
            b,
            "place_order",
            **approval
        )

        assert final["status"] == "PLACED"

        assert final["total"] == 2058

        print("PASS: High-value order placed after second approval")

        await ok(
            b,
            "cancel_order",
            order_id=final["order_id"]
        )

        print()
        print("ALL MCP ORDER TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
