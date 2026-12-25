from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx

from backend.genie.food import Food, merge
from backend.genie.intent import parse
from backend.genie.language import LanguageGenie


class FoodTests(IsolatedAsyncioTestCase):

    def test_constraints(self):

        local = parse(
            "two jain dosas without gluten under 600 in 30 minutes",
            budget=900
        )

        # Simulate an incorrect model prediction
        plan = Food(
            action="search",
            dish="dosa",
            cuisine="",
            quantity=2,
            diet="nonveg",
            avoid=["peanut"],
            total_cap=5000,
            eta=90,
            spice="any"
        )

        result = merge(local, plan, 900)

        # 599 rupees divided between two servings
        self.assertEqual(
            result.filters["max_price"],
            299
        )

        self.assertEqual(
            result.filters["diet"],
            "jain"
        )

        self.assertEqual(
            result.filters["max_eta"],
            30
        )

        self.assertEqual(
            result.filters["allergens"],
            ["gluten", "peanut"]
        )

        # Conflicting quantity requires clarification
        plan.quantity = 1

        self.assertIsNone(
            merge(local, plan, 900)
        )

    async def test_timeout(self):

        bot = LanguageGenie(None, 400)

        with patch(
            "backend.genie.language.structured",
            side_effect=httpx.ReadTimeout("simulated")
        ) as model:

            # Use phrasing outside the deterministic Hinglish grammar.
            await bot.reply("bhai dosa jaisa kuch recommend karoge")

            model.assert_awaited_once()

            # No MCP tool should execute
            self.assertFalse(bot.trace)

            # No order approval should exist
            self.assertFalse(bot.pending)

            await bot.reply("yes")

            self.assertFalse(bot.trace)

            model.assert_awaited_once()
