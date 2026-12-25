from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from backend.genie.food import Food
from backend.genie.language import LanguageGenie, Choice
from backend.genie.selection import explicit_pick, normalize, Pick


class Followups(IsolatedAsyncioTestCase):
    def setUp(self):
        self.bot = LanguageGenie(None, 1000)
        self.bot.profile = {"diet": "veg", "city": "Bengaluru", "allergens": ["egg"]}
        self.bot.vocabulary = {"masala dosa", "kadai paneer"}
        self.bot.tool = AsyncMock(side_effect=self.tool)
        self.items = []
        self.model = patch("backend.genie.language.structured", side_effect=AssertionError("Unexpected model call"))
        self.model.start()
        self.addCleanup(self.model.stop)

    async def tool(self, name, **fields):
        if name == "search_restaurants":
            return {"matches": [
                {"restaurant_name": "Cafe " + str(i), "eta_minutes": 15 + i,
                 "dish": {"id": f"D000{i}", "price": price, "name": "Masala Dosa", "prep_minutes": 10}}
                for i, price in enumerate((272, 343), 1)
            ]}
        if name == "view_cart":
            return {"items": self.items, "version": 0}
        if name == "add_to_cart":
            self.items.append((fields["dish_id"], fields["quantity"]))
            return {"version": 1}
        if name == "preview_order":
            dish, qty = self.items[0]
            price = 272 if dish == "D0001" else 343
            return {"restaurant": "Cafe", "confirmation_id": "server-only", "total": price * qty,
                    "items": [{"name": "Masala Dosa", "quantity": qty, "price": price}]}
        self.fail(f"Unexpected tool {name}")

    async def test_opening_choices_and_paraphrases(self):
        b = self.bot
        await b.reply("hello")
        self.assertEqual(len(b.suggestions), 3)
        for text in ("like something spicy", "I'd like something spicy", "I feel like something spicy",
                     "can I get something really spicy", "I’m in the mood for something spicy"):
            await b.reply(text)
            self.assertEqual(b.tool.await_args.kwargs["min_spice"], 4)
            self.assertNotIn("dish_name", b.tool.await_args.kwargs)
        for text, cuisine in [("A light meal", "Healthy"), ("Dessert", "Desserts")]:
            await b.reply(text)
            self.assertEqual(b.tool.await_args.kwargs["cuisine"], cuisine)
            self.assertNotIn("dish_name", b.tool.await_args.kwargs)

    async def test_incomplete_speech_and_city(self):
        b = self.bot
        for text in ("can I not know what things are available in", "what dishes can I get",
                     "what is available in Bengaluru", "what all items are available"):
            await b.reply(text)
            self.assertNotIn("dish_name", b.tool.await_args.kwargs)
        b.tool.reset_mock()
        self.assertIn("Bengaluru", await b.reply("what is available in Delhi"))
        b.tool.assert_not_awaited()
        await b.reply("yes")
        b.tool.assert_awaited_once()
        self.assertFalse(self.items)

    async def test_new_dish_keeps_restrictions(self):
        b = self.bot
        await b.reply("like something spicy under ₹400 in 30 min no peanuts")
        await b.reply("producer give me dosa")
        self.assertEqual(b.tool.await_args.kwargs, {
            "diet": "veg", "allergens": ["egg", "peanut"], "max_price": 399,
            "dish_name": "dosa", "max_eta": 30})

    async def test_negation_questions_and_noise_never_select(self):
        b = self.bot
        await b.reply("dosa")
        b.tool.reset_mock()
        for msg in ("don't option 2 3 servings", "don’t add option 1", "option 2 and 3",
                    "which one is cheapest?", "option 1?", "is option 2 quicker?",
                    "option 1 or option 2", "Mount option to with three servings",
                    "option 1 with zero servings", "choose option 1 and place order"):
            with self.subTest(msg=msg):
                await b.reply(msg)
                self.assertFalse(b.pending)
                self.assertEqual(b.quantity, 1)
                self.assertEqual(len(b.options), 2)
                b.tool.assert_not_awaited()

    async def test_do_not_drop_new_allergen_on_choice(self):
        b = self.bot
        await b.reply("dosa")
        await b.reply("option 2 without peanuts")
        self.assertFalse(b.options)
        await b.reply("yes")
        self.assertFalse(self.items)
        await b.reply("dosa")
        self.assertEqual(b.tool.await_args.kwargs["allergens"], ["egg", "peanut"])

    async def test_option_and_quantity_budget_recovery(self):
        b = self.bot
        await b.reply("dosa")
        b.tool.reset_mock()
        msg = await b.reply("option two with three servings")
        for x in ("₹1029", "₹29 over", "₹816", "₹686"):
            self.assertIn(x, msg)
        b.tool.assert_not_awaited()
        self.assertEqual(b.quantity, 1)
        self.assertEqual(b.suggestions, ["Option 1, 3 servings", "Option 2, 2 servings"])
        await b.reply(b.suggestions[1])
        self.assertEqual(self.items, [("D0002", 2)])
        self.assertEqual(b.pending["total"], 686)
        self.assertEqual([c.args[0] for c in b.tool.await_args_list],
                         ["view_cart", "add_to_cart", "preview_order"])

    async def test_number_depends_on_last_question(self):
        b = self.bot
        await b.reply("dosa")
        self.assertIn("Did you mean", await b.reply("1"))
        self.assertFalse(self.items)
        await b.reply("option")
        await b.reply("two?")
        self.assertFalse(self.items)
        await b.reply("option")
        await b.reply("two")
        self.assertEqual(self.items, [("D0002", 1)])
        self.assertTrue(b.pending)

    async def test_model_cannot_turn_questions_into_cart_edits(self):
        b = self.bot
        await b.reply("dosa")
        with patch("backend.genie.language.interpret", return_value=Choice(action="option", number=2)):
            await b.reply("how much would the other one cost?")
            await b.reply("that sounds tempting")
        self.assertFalse(self.items)
        self.assertTrue(b.options)

    async def test_model_rank_must_match_explicit_command(self):
        b = self.bot
        await b.reply("dosa")
        with patch("backend.genie.language.interpret", return_value=Choice(action="cheapest", number=0)) as model:
            await b.reply("get me some details")
            await b.reply("pick the quicker one")
            self.assertFalse(self.items)
            await b.reply("get me the cheaper one")
            self.assertEqual(model.await_count, 3)
            self.assertEqual(self.items, [("D0001", 1)])
            self.assertTrue(b.pending)

    async def test_filter_only_model_plan(self):
        b = self.bot
        plan = Food(action="search", dish="", cuisine="", quantity=1, diet="", avoid=[],
                    total_cap=290, eta=28, spice="any")
        with patch("backend.genie.language.structured", return_value=plan):
            await b.reply("anything in less than half an hour around two ninety")
        self.assertEqual(b.tool.await_args.kwargs["max_eta"], 28)
        self.assertEqual(b.tool.await_args.kwargs["max_price"], 290)

    def test_compositional_selections(self):
        for text in ("option one with three servings", "option 1, 3 servings", "3 plates of option one",
                     "give me option 1 for 3", "choice 1 x 3", "option one and three portions"):
            self.assertEqual(explicit_pick(normalize(text)), Pick(1, 3))
        for text in ("option 1 and 2", "option to", "skip option 2", "maybe option 1", "one or two"):
            self.assertIsNone(explicit_pick(text))
