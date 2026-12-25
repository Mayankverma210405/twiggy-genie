import os
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from backend.genie.language import LanguageGenie
from backend.main import health_check
from scripts.check_public import REPO, verify


class ReleaseChecks(IsolatedAsyncioTestCase):
    async def test_spoken_price_time(self):
        for text, price, eta in [
            ("I have ₹300 and half an hour. Kuch spicy veg dikhao, no peanuts please.", 300, 30),
            ("My budget is Rs. 400 and 25 min. Spicy veg without peanuts", 400, 25),
            ("I've got 250 rupees and half an hour, spicy vegetarian food without peanuts", 250, 30),
            ("Spicy veg under 270 rupees within half an hour without peanuts", 269, 30),
            ("Kuch teekha veg dikhao under Rs. 300 aadhe ghante mein bina peanuts", 299, 30),
            ("I have ₹900 and half an hour. Spicy vegetarian food without peanuts", 500, 30),
        ]:
            with self.subTest(text=text):
                bot = LanguageGenie(None, 500)
                bot.profile = {"allergens": ["egg"], "diet": "nonveg", "city": "Delhi"}
                bot.tool = AsyncMock(return_value={"matches": []})
                with patch("backend.genie.language.structured") as model:
                    await bot.reply(text)
                    model.assert_not_awaited()
                bot.tool.assert_awaited_once_with("search_restaurants", max_eta=eta, max_price=price,
                                                 min_spice=4, allergens=["egg", "peanut"], diet="veg")
                self.assertFalse(bot.pending)

    async def test_unknown_allergy_does_not_become_a_browse(self):
        bot = LanguageGenie(None, 500)
        bot.tool = AsyncMock()
        await bot.reply("I have ₹300 and half an hour. Spicy veg without sesame")
        bot.tool.assert_not_awaited()

    def test_health_revision_allowlist(self):
        for raw, expected in [("a" * 40, "a" * 12), ("private data", None), ("", None)]:
            with patch.dict(os.environ, {"VERCEL_GIT_COMMIT_SHA": raw}):
                self.assertEqual(health_check()["revision"], expected)

    def test_repository_checks(self):
        meta = {"full_name": REPO, "private": False, "created_at": "2026-12-20T18:31:00Z"}
        with patch("builtins.print"):
            verify(meta, "abc", "abc")
        for updates, sha in [({"created_at": "2026-12-20T18:29:00Z"}, "abc"),
                             ({"private": True}, "abc"), ({}, "def")]:
            with self.assertRaises(SystemExit):
                verify(meta | updates, sha, "abc")
