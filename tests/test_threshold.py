"""Exercise both sides of the high-value boundary with unmodified v1 prices."""
from unittest import TestCase

from tests.test_auth import request
from tests.test_cart import customer, edit
from tests.test_place import place


class ThresholdTests(TestCase):
    def test_approval_boundary(self):
        for city, lines, total in [
            ("Pune", [("D0101", 10), ("D0106", 5)], 2000),
            ("Bengaluru", [("D0001", 5), ("D0002", 1)], 2001),
        ]:
            with self.subTest(total=total):
                token = customer(city=city, diet="nonveg", budget=total)
                version = 0
                for dish, n in lines:
                    status, cart = edit(token, "add", dish_id=dish, quantity=n,
                                        expected_version=version)
                    self.assertEqual(status, 200)
                    version = cart["version"]
                status, quote = request("/api/orders/preview", token=token,
                                        data={"expected_version": version})
                self.assertEqual(status, 200)
                self.assertEqual(quote["total"], total)
                self.assertEqual(quote["requires_second_confirmation"], total > 2000)
                self.assertGreater(quote["eta_minutes"], 0)
                cid = quote["confirmation_id"]
                status, result = place(token, cid)
                self.assertEqual(status, 200)
                if total > 2000:
                    self.assertEqual(result["status"], "SECOND_CONFIRMATION_REQUIRED")
                    self.assertNotIn("order_id", result)
                    self.assertEqual(request("/api/cart", token=token)[1], cart)
                    status, result = place(token, cid, second_confirmation_id=result["second_confirmation_id"])
                    self.assertEqual(status, 200)
                self.assertEqual(result["status"], "PLACED")
                self.assertEqual(result["total"], total)
                self.assertEqual(place(token, cid)[0], 409)
