import unittest

from uuid import UUID

from tests.test_auth import request
from tests.test_cart import customer, edit


PATH = "/api/orders/preview"


class PreviewTests(unittest.TestCase):

    def test_preview(self):

        token = customer()

        status, cart = edit(
            token,
            "add",
            dish_id="D0001"
        )

        self.assertEqual(status, 200)

        data = {
            "expected_version": cart["version"]
        }

        status, quote = request(
            PATH,
            data=data,
            token=token
        )

        self.assertEqual(status, 200)

        # Validate confirmation UUID
        UUID(quote["confirmation_id"])

        self.assertEqual(quote["total"], 343)
        self.assertEqual(quote["eta_minutes"], 31)
        self.assertEqual(quote["location_source"], "city_estimate")

        self.assertFalse(
            quote["requires_second_confirmation"]
        )

        # Preview must preserve the cart
        self.assertEqual(
            request("/api/cart", token=token)[1],
            cart
        )

        # Change the cart after preview
        edit(
            token,
            "set",
            dish_id="D0001",
            quantity=2
        )

        status, error = request(
            PATH,
            data=data,
            token=token
        )

        self.assertEqual(status, 409)
        self.assertEqual(error["detail"], "STALE_CART")

    def test_high_value(self):

        token = customer(budget=3000)

        status, cart = edit(
            token,
            "add",
            dish_id="D0001",
            quantity=6
        )

        self.assertEqual(status, 200)

        status, quote = request(
            PATH,
            data={"expected_version": 1},
            token=token
        )

        self.assertEqual(status, 200)

        self.assertEqual(quote["total"], 2058)

        self.assertTrue(
            quote["requires_second_confirmation"]
        )

    def test_protection(self):

        token = customer()

        # Unauthenticated request
        self.assertEqual(
            request(
                PATH,
                data={"expected_version": 0}
            )[0],
            401
        )

        # Empty cart
        self.assertEqual(
            request(
                PATH,
                data={"expected_version": 0},
                token=token
            )[0],
            409
        )

        # Attempt to manipulate the total
        self.assertEqual(
            request(
                PATH,
                data={"total": 1},
                token=token
            )[0],
            422
        )
