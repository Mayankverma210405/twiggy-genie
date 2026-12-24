from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from backend.genie.language import LanguageGenie


class NamedSearchTests(IsolatedAsyncioTestCase):

    async def test_dish_with_exclusion(self):

        bot = LanguageGenie(None, 4000)

        # Simulate a verified catalogue result
        row = {
            "dish": {
                "name": "Mysore Masala Dosa",
                "price": 343
            },
            "restaurant_name": "Chaat Hub 1",
            "eta_minutes": 31
        }

        bot.tool = AsyncMock(
            return_value={"matches": [row]}
        )

        # Verify an exact match needs no LLM interpretation
        with patch(
            "backend.genie.language.structured"
        ) as model:

            await bot.reply(
                "Mysore Masala Dosa without gluten"
            )

            model.assert_not_awaited()

        # Verify exactly one MCP call
        bot.tool.assert_awaited_once()

        call = bot.tool.await_args

        self.assertEqual(
            call.args,
            ("search_restaurants",)
        )

        # Verify the allergen was preserved
        self.assertEqual(
            call.kwargs["allergens"],
            ["gluten"]
        )

        self.assertEqual(bot.options, [row])

        # Searching must never authorize an order
        self.assertIsNone(bot.pending)
