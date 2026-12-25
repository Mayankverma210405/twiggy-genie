from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from backend.genie.language import LanguageGenie


class DiscoveryTurns(IsolatedAsyncioTestCase):
    def setUp(self):
        self.bot = LanguageGenie(None, 500)
        self.bot.profile = {"city": "Bengaluru", "diet": "veg", "allergens": ["egg"]}
        matches = [{"restaurant_name": "Cafe", "eta_minutes": 20,
                    "dish": {"name": "Dosa", "price": 100}}]
        self.bot.tool = AsyncMock(return_value={"matches": matches})
        fake = patch("backend.genie.language.structured", side_effect=AssertionError("Unexpected model call"))
        fake.start()
        self.addCleanup(fake.stop)

    async def test_sweet_replaces_spicy_only(self):
        bot = self.bot
        await bot.reply("something spicy under 300 in 30 min without peanuts")
        await bot.reply("okiee")
        self.assertTrue(bot.options)
        self.assertEqual(bot.tool.await_count, 1)
        await bot.reply("i want sweet")
        self.assertEqual(bot.tool.await_args.kwargs, {
            "max_price": 299, "diet": "veg", "allergens": ["egg", "peanut"],
            "max_eta": 30, "cuisine": "Desserts"})

    async def test_browse_and_time_only(self):
        bot = self.bot
        await bot.reply("dosa without gluten")
        await bot.reply("okie what dishes do we have")
        self.assertNotIn("dish_name", bot.tool.await_args.kwargs)
        await bot.reply("i want something that can be ready in 30 minutes")
        self.assertEqual(bot.tool.await_args.kwargs, {
            "max_price": 500, "diet": "veg", "allergens": ["egg", "gluten"], "max_eta": 30})

    async def test_romanized_filters(self):
        bot = self.bot
        await bot.reply("Bhai, 300 ke andar kuch teekha veg, peanut nahi, 30 minute mein")
        self.assertEqual(bot.tool.await_args.kwargs, {
            "max_price": 299, "diet": "veg", "allergens": ["egg", "peanut"],
            "max_eta": 30, "min_spice": 4})
        await bot.reply("kuch meetha dikhao")
        self.assertEqual(bot.tool.await_args.kwargs["cuisine"], "Desserts")
        self.assertNotIn("min_spice", bot.tool.await_args.kwargs)
        await bot.reply("aur dikhao")
        self.assertIn("peanut", bot.tool.await_args.kwargs["allergens"])

    async def test_quantity_does_not_authorize(self):
        bot = self.bot
        await bot.reply("bhai do dosa chahiye")
        self.assertEqual(bot.quantity, 2)
        self.assertEqual(bot.tool.await_args.kwargs["dish_name"], "dosa")
        await bot.reply("teen kar do")
        self.assertEqual(bot.quantity, 3)
        self.assertEqual(bot.tool.await_count, 1)
        bot.pending = {"confirmation_id": "private"}
        self.assertIn("yes or no", await bot.reply("okay"))
        self.assertEqual(bot.tool.await_count, 1)
        await bot.reply("bina sesame ke")
        self.assertFalse(bot.pending)
        await bot.reply("yes")
        self.assertEqual(bot.tool.await_count, 1)

    async def test_summary_precedes_read(self):
        bot = self.bot
        seen = []
        bot.emit = seen.append

        async def lookup(name, **kwargs):
            self.assertEqual(name, "search_restaurants")
            self.assertTrue(seen)
            self.assertIn("peanut", seen[0]["text"])
            return {"matches": []}

        bot.tool = lookup
        answer = await bot.reply("dosa bina moongfali ke")
        self.assertTrue(answer.startswith("".join(item["text"] for item in seen)))
