import asyncio
import sys

import httpx

from backend.genie.engine import Genie
from scripts.smoke_mcp import BASE, connect
from scripts.smoke_mcp_orders import blocked


async def check(bot):

    # Find a known vegetarian dish
    await bot.reply("Mysore Masala Dosa without gluten")

    number = next(
        i for i, x in enumerate(bot.options, 1)
        if x["restaurant_id"] == "R001"
    )

    await bot.reply(f"option {number}")

    assert bot.pending["items"][0]["dish_id"] == "D0001"

    # Test quantity reduction
    await bot.reply("make it three")

    assert bot.pending["items"][0]["quantity"] == 3

    await bot.reply("make it two")

    assert bot.pending["total"] == 686

    print("PASS: Quantity decreased from three to two")

    # Verify failed replacements preserve the original cart
    original = await bot.tool("view_cart")

    for version, replacement, reason in [
        (original["version"], "D0002", "DIET"),
        (original["version"] - 1, "D0005", "STALE_CART")
    ]:

        await blocked(
            bot.session,
            "add_to_cart",
            reason,
            action="swap",
            dish_id="D0001",
            replacement_id=replacement,
            expected_version=version
        )

        assert await bot.tool("view_cart") == original

    print("PASS: Unsafe and stale swaps preserved the cart")

    # Attempt to remove an unrelated dish
    await bot.reply("remove the paneer")

    assert not bot.pending

    await bot.reply("yes")

    assert "place_order" not in bot.trace
    assert await bot.tool("view_cart") == original

    print("PASS: Incorrect dish reference handled safely")

    # Request a less spicy replacement
    await bot.reply("checkout")

    old = bot.pending

    print(
        await bot.reply(
            "swap the dosa for something less spicy"
        )
    )

    assert bot.trace == [
        "get_menu",
        "add_to_cart",
        "preview_order"
    ]

    assert (
        bot.pending["confirmation_id"]
        != old["confirmation_id"]
    )

    assert (
        bot.pending["cart_version"]
        == old["cart_version"] + 1
    )

    item = bot.pending["items"][0]

    menu = await bot.tool(
        "get_menu",
        restaurant_id="R001"
    )

    dish = next(
        d for d in menu["dishes"]
        if d["id"] == item["dish_id"]
    )

    assert dish["spice_level"] < 4
    assert "gluten" not in dish["allergens"]
    assert item["quantity"] == 2

    print("PASS: Less spicy replacement")
    print("PASS: Quantity preserved")
    print("PASS: Allergen exclusion preserved")
    print("PASS: Fresh confirmation generated")

    # Test removal
    await bot.reply("remove it")

    assert not bot.pending
    assert not (await bot.tool("view_cart"))["items"]

    await bot.reply("yes")

    assert not bot.order_id
    assert "place_order" not in bot.trace

    print("PASS: Removal cleared approval")

    print()
    print("ALL GENIE EDIT TESTS PASSED")


async def main():

    if BASE != "http://127.0.0.1:8001":
        raise SystemExit("Local MCP only")

    profile = {
        "city": "Bengaluru",
        "diet": "veg",
        "allergens": [],
        "budget": 4000
    }

    # Create an isolated evaluation customer
    async with httpx.AsyncClient(
        base_url=BASE,
        trust_env=False
    ) as api:

        response = await api.post(
            "/api/eval/token",
            json=profile
        )

        response.raise_for_status()

    # Establish a real MCP client connection
    async with connect(response.json()["token"]) as session:

        ai_mode = "--ai" in sys.argv

        if ai_mode:

            import os
            from backend.genie.language import LanguageGenie

            if not os.getenv("GROQ_API_KEY"):
                raise SystemExit("Missing GROQ_API_KEY")

            bot = LanguageGenie(session, profile["budget"])

            print("AI mode enabled for restaurant selection")

            if "--test" in sys.argv:

                from scripts.smoke_language import check_language

                return await check_language(bot)

        else:

            bot = Genie(session, profile["budget"])

        if "--test" in sys.argv:
            return await check(bot)

        print()
        print("========== TWIGGY GENIE ==========")
        print("City: Bengaluru")
        print("Diet: Vegetarian")
        print("Budget: ₹4000")
        print("Type exit to quit.")
        print()

        while True:

            try:
                text = (
                    await asyncio.to_thread(input, "You> ")
                ).strip()

            except EOFError:
                return

            if text.lower() in {"exit", "quit"}:
                return

            if text:

                print()
                print("Genie>", await bot.reply(text))

                print(
                    "Tools>",
                    " → ".join(bot.trace) or "none"
                )

                print()


if __name__ == "__main__":
    asyncio.run(main())
