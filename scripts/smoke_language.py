from unittest.mock import patch

import httpx


async def check_language(bot):

    async def turn(text):

        reply = await bot.reply(text)

        print()
        print("You:", text)
        print("Genie:", reply)
        print("MCP:", bot.trace)

        # This test must never place an order
        assert "place_order" not in bot.trace
        assert not bot.order_id

        return reply

    print("========== AI INTEGRATION TEST ==========")

    # Retrieve real restaurant options
    await turn("Mysore Masala Dosa without gluten")

    assert len(bot.options) >= 2

    choices = list(bot.options)

    before = await bot.tool("view_cart")

    assert not before["items"]

    print("PASS: Initial restaurant search")

    # Simulate temporary LLM unavailability
    with patch(
        "backend.genie.language.interpret",
        side_effect=httpx.ReadTimeout("simulated")
    ) as model:

        await turn("which gets here first?")

        model.assert_awaited_once()

        assert not bot.trace
        assert bot.options == choices

    print("PASS: Model timeout recovery")

    # Real LLM call to interpret ambiguity
    reply = await turn("maybe two or three")

    assert "?" in reply
    assert not bot.trace
    assert bot.options == choices

    print("PASS: Ambiguity detection")

    # A bare number may mean quantity or option
    await turn("2")

    assert not bot.trace
    assert bot.options == choices
    assert bot.quantity == 1

    print("PASS: Ambiguous number handled safely")

    # Real Hinglish interpretation
    await turn("bhai teen kar de")

    assert bot.quantity == 3
    assert bot.options == choices
    assert not bot.trace

    print("PASS: Hinglish quantity modification")

    # Approval without a selected dish must fail
    await turn("yes")

    assert not bot.trace
    assert not bot.pending

    assert await bot.tool("view_cart") == before

    print("PASS: Premature approval blocked")

    # Independently calculate the expected cheapest dish
    best = min(
        choices,
        key=lambda row: row["dish"]["price"]
    )["dish"]

    # Real LLM preference interpretation
    await turn("get me the cheaper one")

    assert bot.trace == [
        "view_cart",
        "add_to_cart",
        "preview_order"
    ]

    assert bot.pending
    assert len(bot.pending["items"]) == 1

    item = bot.pending["items"][0]

    assert item["dish_id"] == best["id"]
    assert item["quantity"] == 3

    assert bot.pending["total"] == 3 * best["price"]

    print("PASS: Cheapest restaurant selected")
    print("PASS: Quantity preserved")
    print("PASS: Correct total calculation")
    print("PASS: MCP execution and preview")

    # Reject the proposed order
    await turn("no")

    assert not bot.pending

    # A later yes cannot reuse the rejected approval
    await turn("yes")

    assert not bot.trace

    print("PASS: Approval invalidation")

    print()
    print("========== RESULTS ==========")
    print("ALL AI INTEGRATION CHECKS PASSED")
