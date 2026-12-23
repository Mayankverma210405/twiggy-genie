import unittest

from tests.test_auth import request
from tests.test_cart import customer


class CartReplayTests(unittest.TestCase):

    def test_same_add_cannot_apply_twice(self):

        # Create a fresh customer
        token = customer()

        # Prepare the cart modification
        data = {
            "action": "add",
            "dish_id": "D0001",
            "quantity": 1,
            "expected_version": 0
        }

        # First request should succeed
        status, first = request(
            "/api/cart",
            data=data,
            token=token
        )

        self.assertEqual(status, 200)
        self.assertEqual(first["version"], 1)
        self.assertEqual(first["total"], 343)

        # Repeat the exact same request
        status, error = request(
            "/api/cart",
            data=data,
            token=token
        )

        # Reject the outdated cart version
        self.assertEqual(status, 409)
        self.assertEqual(error["detail"], "STALE_CART")

        # Verify nothing was duplicated
        status, saved = request(
            "/api/cart",
            token=token
        )

        self.assertEqual(status, 200)
        self.assertEqual(saved, first)
        self.assertEqual(saved["items"][0]["quantity"], 1)
