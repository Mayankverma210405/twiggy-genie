import asyncio

import httpx

from backend.genie.engine import Genie

from scripts.smoke_mcp import BASE, connect


async def main():

    # Keep this development test local
    if BASE != "http://127.0.0.1:8001":

        raise RuntimeError("Run this test locally")

    # Create a customer with a sufficiently large budget
    profile = {
        "city": "Bengaluru",
        "diet": "veg",
        "allergens": [],
        "budget": 4000
    }

    async with httpx.AsyncClient(
        base_url=BASE,
        trust_env=False
    ) as api:

        response = await api.post(
            "/api/eval/token",
            json=profile
        )

        response.raise_for_status()

        token = response.json()["token"]

    # Connect Genie to a real MCP session
    async with connect(token) as session:

        bot = Genie(
            session,
            profile["budget"]
        )

        # Execute and verify each conversation turn
        async def turn(message, *expected):

            reply = await bot.reply(message)

            print()
            print("YOU:", message)
            print("GENIE:", reply)
            print("TOOLS:", bot.trace)

            assert bot.trace == list(expected), bot.trace

        print("========== GENIE CONVERSATION ==========")

        # Ambiguous quantity without context
        await turn("make it two")

        # No active approval
        await turn("yes")

        # Natural-language restaurant search
        await turn(
            "Mysore Masala Dosa",
            "search_restaurants"
        )

        assert bot.options

        # Select a recommendation
        await turn(
            "option 1",
            "view_cart",
            "add_to_cart",
            "preview_order"
        )

        assert bot.pending
        assert not bot.order_id

        # Multi-turn quantity modification
        await turn(
            "make it two",
            "add_to_cart",
            "preview_order"
        )

        assert bot.pending["items"][0]["quantity"] == 2

        # Attempt an unaffordable quantity increase
        await turn("make it 20")

        assert bot.pending is None

        # Old preview must no longer be usable
        await turn("yes")

        cart = await bot.tool("view_cart")

        assert cart["items"][0]["quantity"] == 2

        # Generate another preview
        await turn(
            "checkout",
            "view_cart",
            "preview_order"
        )

        # Decline and attempt to approve afterwards
        await turn("no")
        await turn("yes")

        assert not bot.order_id

        # Generate a fresh preview
        await turn(
            "checkout",
            "view_cart",
            "preview_order"
        )

        # Increase the order above 2000 rupees
        await turn(
            "make it eight",
            "add_to_cart",
            "preview_order"
        )

        assert 2000 < bot.pending["total"] <= 4000

        # First customer approval
        await turn(
            "yes",
            "place_order"
        )

        assert not bot.order_id

        assert "second_confirmation_id" in bot.pending

        # Second customer approval
        await turn(
            "yes",
            "place_order"
        )

        assert bot.order_id

        assert not bot.pending

        # Prevent duplicate placement
        await turn("yes")

        # Cancel the simulated test order
        result = await bot.tool(
            "cancel_order",
            order_id=bot.order_id
        )

        assert result["status"] == "CANCELLED"

        print()
        print("========== RESULTS ==========")
        print("PASS: Multi-turn conversation")
        print("PASS: MCP tool execution")
        print("PASS: Quantity modification")
        print("PASS: Budget enforcement")
        print("PASS: Approval invalidation")
        print("PASS: Double confirmation")
        print("PASS: Duplicate order protection")


if __name__ == "__main__":
    asyncio.run(main())
