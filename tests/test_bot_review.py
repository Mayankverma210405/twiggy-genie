"""Real chat, MCP and cart checks on the seeded local v1 test server."""
import unittest

import httpx

from backend.genie.state import recovery_state


class BotReview(unittest.TestCase):
    def setUp(self):
        self.api = httpx.Client(base_url="http://127.0.0.1:8001", timeout=30, trust_env=False)
        self.addCleanup(self.api.close)
        self.fresh()

    def fresh(self):
        self.api.headers.pop("Authorization", None)
        res = self.api.post("/api/eval/token", json={
            "city": "Bengaluru", "diet": "veg", "budget": 1000, "allergens": []
        })
        self.api.headers["Authorization"] = "Bearer " + res.raise_for_status().json()["token"]
        self.version = 0

    def turn(self, message):
        res = self.api.post("/api/chat", json={"message": message, "version": self.version})
        out = res.raise_for_status().json()
        self.version += 1
        self.assertEqual(out["version"], self.version)
        self.assertIsNone(out["last_order_id"])
        self.assertNotIn("place_order", out["tools"])
        return out

    def cart(self):
        return self.api.get("/api/cart").raise_for_status().json()

    def dabeli(self):
        self.turn("show menu")
        self.assertTrue(self.turn("option 1")["awaiting_confirmation"])
        # D2718 lists peanut and gluten in v1.
        self.assertEqual(self.cart()["items"][0]["dish_id"], "D2718")

    def test_late_restrictions_prevent_approval(self):
        for phrase in ("I am allergic to dairy and peanuts", "avoid peanuts",
                       "I have a peanut allergy", "no soy, dairy or gluten"):
            with self.subTest(phrase=phrase):
                self.fresh()
                self.dabeli()
                basket = self.cart()
                self.turn(phrase)
                self.turn("new search")
                self.assertIn("conflicts", self.turn("checkout")["reply"])
                self.turn("yes")
                self.assertEqual(basket, self.cart())
                self.turn("remove it")
                self.assertFalse(self.cart()["items"])

    def test_unknown_exclusion_blocks_later_checkout(self):
        self.dabeli()
        for phrase in ("no dairy or sesame", "new search", "checkout", "yes"):
            result = self.turn(phrase)
            self.assertFalse(result["awaiting_confirmation"])
            self.assertFalse(result["tools"])
        self.turn("withdraw unverified restriction")
        self.assertIn("dairy", self.turn("show menu")["reply"])

    def test_question_never_edits_cart(self):
        self.turn("dosa")
        self.turn("pehla wala?")
        self.assertFalse(self.cart()["items"])
        self.turn("option 1")
        before = self.cart()
        self.assertEqual(before["total"], 272)
        for msg in ("remove it?", "make it two?", "do kar do?", "swap it for something milder?"):
            self.turn("checkout")
            self.assertFalse(self.turn(msg)["tools"])
            self.assertEqual(before, self.cart())

    def test_fastest_is_chosen_before_grouping(self):
        self.assertIn("15 min", self.turn("fastest food")["reply"].splitlines()[2])
        self.assertIn("₹92", self.turn("cheapest food")["reply"].splitlines()[2])

    def test_total_and_explicit_budget_change(self):
        self.assertIn("₹549 total", self.turn("two dosas under 550")["reply"])
        self.assertIn("₹700 total", self.turn("actually make it up to 700")["reply"])
        self.assertIn("₹1000 total", self.turn("up to ₹2000")["reply"])
        self.assertIn("₹600 total", self.turn("get me 2 dosas for ₹600")["reply"])

    def test_cart_questions_and_decline(self):
        self.turn("dosa")
        self.turn("add the cheapest one")
        self.assertIn("₹272", self.turn("how much is it?")["reply"])
        self.turn("yes")
        self.turn("checkout")
        self.assertIn("17 minutes", self.turn("how long will it take?")["reply"])
        self.turn("checkout")
        self.turn("no")
        self.turn("remove it")
        self.assertEqual(self.cart()["total"], 0)

    def test_failure_preserves_limits_without_approval(self):
        keep = {"browse": {"allergens": ["peanut"]}, "limit": 300, "unverified": True}
        self.assertEqual(recovery_state(dict(keep, pending={"secret": True}, options=[1])), keep)

    def test_conditional_approval_and_clear_cart(self):
        self.turn("dosa")
        self.turn("option 1")
        cart = self.cart()
        self.assertIn("₹544", self.turn("can you add one more?")["reply"])
        self.turn("checkout")
        self.assertFalse(self.turn("yes but change it to two")["awaiting_confirmation"])
        self.turn("yes")
        self.assertIn("Remove it", self.turn("clear cart")["suggestions"])
        self.assertEqual(self.cart(), cart)
        self.turn("remove it")
        self.assertFalse(self.cart()["items"])

    def test_ratings_and_multiple_dishes(self):
        reply = self.turn("I want something rated above 4.5")
        self.assertIn("Restaurant rating > 4.5/5", reply["reply"])
        self.assertIn("Which option", reply["reply"])
        self.assertIn("one dish at a time", self.turn("I want a dosa and a drink")["reply"])
        self.assertFalse(self.cart()["items"])
