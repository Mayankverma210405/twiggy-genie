from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from backend.genie import menu
from backend.genie.language import Choice, LanguageGenie
from tests.test_conversation import row


class BrowseTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.bot = LanguageGenie(None, 500)
        self.bot.profile = {"city": "Bengaluru", "diet": "veg", "allergens": ["egg"]}
        self.bot.vocabulary = {"dabeli", "dabeli (large)", "rasmalai", "rasmalai (large)"}
        self.rows = [row("Dabeli (Large)"), row(), row("Rasmalai (Large)", 148), row("Idli")]
        self.bot.tool = AsyncMock(return_value={"matches": self.rows})
        self.bot.select = AsyncMock(return_value="preview")

    async def test_browse_without_provider(self):
        b = self.bot
        with patch("backend.genie.language.structured", side_effect=TimeoutError) as model:
            await b.reply("show me the menu for options under 300 without peanuts")
            await b.reply("I want to see the Meenu")
            for message in ("have only three options", "I have only three options for me",
                            "do I only have three options?", "are there more options?"):
                self.assertIn("4 restaurants", await b.reply(message))
            self.assertIn("4–4", await b.reply("more options"))
            self.assertIn("last page", await b.reply("show more"))
            self.assertIn("1–3", await b.reply("previous page"))
            self.assertEqual(b.tool.await_count, 4)
            for call in b.tool.await_args_list:
                self.assertEqual(call.args, ("search_restaurants",))
                self.assertEqual(call.kwargs["max_price"], 299)
                self.assertEqual(set(call.kwargs["allergens"]), {"egg", "peanut"})
            model.assert_not_awaited()
            b.select.assert_not_awaited()

    async def test_exact_choice_only(self):
        b = self.bot
        await b.reply("show menu")
        for message in ("rasmalai large", "give me one rasmalai large?", "large rasmalai"):
            self.assertIn("Option 3", await b.reply(message))
        b.select.assert_not_awaited()
        self.assertEqual(await b.reply("fine give me one rasmalai large"), "preview")
        b.select.assert_awaited_once_with(3, 1)

    async def test_no_guessing_an_edit(self):
        b = self.bot
        b.options = [row("Rasmalai (Large)"), row("Rasmalai (Regular)")]
        self.assertIn("Several", await b.reply("add rasmalai"))
        for text in ("don't add rasmalai large", "add rasmalai small", "add rasmalai large without egg",
                     "add rasmalaai large", "maybe add rasmalai large", "add 1 or 2 rasmalai"):
            self.assertIsNone(await menu.named_choice(b, text, text))
        b.select.assert_not_awaited()

    async def test_unique_correction_read_only(self):
        b = self.bot
        await b.reply("show menu")
        answer = await b.reply("also want daabeli large")
        self.assertIn("spelling", answer)
        self.assertEqual(b.tool.await_args.kwargs["dish_name"], "dabeli (large)")
        self.assertEqual(menu.resolve("daabeli", {"dabeli", "daabel"}), (None, False))
        b.select.assert_not_awaited()

    async def test_classifier_only_reads(self):
        b = self.bot
        await b.reply("show menu")
        with patch("backend.genie.language.interpret", side_effect=[
            Choice(action="count", number=0), Choice(action="more", number=0)
        ]):
            self.assertIn("4 restaurants", await b.respond("is this everything on offer?"))
            self.assertIn("4–4", await b.respond("what else is on offer?"))
        b.select.assert_not_awaited()
