from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from backend.genie.intent import is_preference_search, parse
from backend.genie.language import LanguageGenie


REQUEST = "order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian"


class PreferenceSearchTests(IsolatedAsyncioTestCase):
    async def test_filters_without_a_dish(self):
        for text in (REQUEST, REQUEST + '"', REQUEST.replace("I'm", "I’m")):
            with self.subTest(text=text):
                bot = LanguageGenie(None, 1000)
                rows = [
                    {"restaurant_name": f"Cafe {i}", "eta_minutes": 25,
                     "dish": {"name": "Test dish", "price": 250}}
                    for i in range(4)
                ]
                bot.tool = AsyncMock(return_value={"matches": rows})
                with patch("backend.genie.language.structured") as model:
                    reply = await bot.reply(text)
                    model.assert_not_awaited()
                bot.tool.assert_awaited_once_with(
                    "search_restaurants", diet="veg", allergens=["peanut"],
                    max_eta=30, min_spice=4, max_price=299
                )
                for word in ("4 matching restaurants", "Vegetarian", "Spice", "₹299",
                             "30 min", "peanut", "Which option"):
                    self.assertIn(word, reply)
                self.assertEqual(len(bot.options), 3)
                self.assertIsNone(bot.pending)

    async def test_empty_result_keeps_filters_and_lower_profile_cap(self):
        bot = LanguageGenie(None, 210)
        bot.tool = AsyncMock(return_value={"matches": []})
        reply = await bot.reply(REQUEST)
        self.assertIn("no matches", reply)
        self.assertIn("₹210", reply)
        self.assertIn("peanut", reply)
        self.assertEqual(bot.tool.await_count, 1)
        self.assertIsNone(bot.pending)

    def test_extra_words_and_approvals_do_not_use_shortcut(self):
        for message in ("something nice", "yes", REQUEST + " without sesame",
                        REQUEST + " dosa", REQUEST + " or Chinese"):
            self.assertFalse(is_preference_search(parse(message, budget=1000)))
