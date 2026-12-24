import unittest

from backend.genie.intent import parse


class IntentTests(unittest.TestCase):

    def test_quantity(self):

        result = parse(
            "two masala dosas under ₹500",
            budget=400
        )

        self.assertEqual(
            result.filters["dish_name"],
            "masala dosa"
        )

        self.assertEqual(result.quantity, 2)

        self.assertEqual(
            result.filters["max_price"],
            200
        )

    def test_constraints(self):

        result = parse(
            "spicy dosa under 300 in 30 minutes, no peanuts"
        )

        self.assertEqual(
            result.filters,
            {
                "dish_name": "dosa",
                "min_spice": 4,
                "max_price": 299,
                "max_eta": 30,
                "allergens": ["peanut"]
            }
        )

    def test_context(self):

        self.assertEqual(
            parse("make it two").action,
            "clarify"
        )

        self.assertEqual(
            parse("make it two", has_target=True).quantity,
            2
        )

        self.assertEqual(
            parse("yes").action,
            "clarify"
        )

        self.assertEqual(
            parse("yes", has_preview=True).action,
            "confirm"
        )

        self.assertNotEqual(
            parse("yes but change it", has_preview=True).action,
            "confirm"
        )

    def test_ambiguity(self):

        self.assertEqual(
            parse("something nice", budget=500).action,
            "clarify"
        )

        self.assertEqual(
            parse("order from Cafe 42").restaurant,
            "cafe 42"
        )
