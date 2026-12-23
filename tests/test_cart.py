import unittest

from tests.test_auth import request


# Create a fresh authenticated test customer
def customer(**overrides):

    profile = {
        "city": "Bengaluru",
        "diet": "veg",
        "allergens": [],
        "budget": 1000
    }

    profile.update(overrides)

    status, data = request(
        "/api/eval/token",
        data=profile
    )

    if status != 200:
        raise AssertionError(
            f"Token endpoint returned {status}"
        )

    return data["token"]


# Send cart modification requests
def edit(token, action, **fields):

    return request(
        "/api/cart",
        data=dict(action=action, **fields),
        token=token
    )


class CartTests(unittest.TestCase):

    # Test cart ownership and normal operations
    def test_edits_and_isolation(self):

        a = customer()
        b = customer()

        status, cart = edit(
            a, "add", dish_id="D0001"
        )

        self.assertEqual(status, 200)
        self.assertEqual(cart["total"], 343)
        self.assertEqual(cart["version"], 1)

        # User B should see an empty cart
        status, other = request(
            "/api/cart",
            token=b
        )

        self.assertEqual(status, 200)
        self.assertEqual(other["items"], [])

        # Change quantity
        status, cart = edit(
            a,
            "set",
            dish_id="D0001",
            quantity=2
        )

        self.assertEqual(status, 200)
        self.assertEqual(cart["total"], 686)

        # Swap dish while preserving quantity
        status, cart = edit(
            a,
            "swap",
            dish_id="D0001",
            replacement_id="D0003"
        )

        self.assertEqual(status, 200)

        self.assertEqual(
            cart["items"][0]["dish_id"],
            "D0003"
        )

        self.assertEqual(
            cart["items"][0]["quantity"],
            2
        )

        # Remove dish
        status, cart = edit(
            a,
            "remove",
            dish_id="D0003"
        )

        self.assertEqual(status, 200)
        self.assertEqual(cart["items"], [])


    # Test safety restrictions
    def test_rejections_preserve_cart(self):

        token = customer(
            budget=500,
            allergens=["gluten"]
        )

        status, original = edit(
            token,
            "add",
            dish_id="D0001"
        )

        self.assertEqual(status, 200)

        cases = [

            (
                dict(action="add", dish_id="D0002"),
                "DIET"
            ),

            (
                dict(action="add", dish_id="D0001"),
                "BUDGET"
            ),

            (
                dict(
                    action="swap",
                    dish_id="D0001",
                    replacement_id="D0003"
                ),
                "ALLERGEN"
            ),

            (
                dict(action="clear", expected_version=0),
                "STALE_CART"
            ),

            (
                dict(action="add", dish_id="D0301"),
                "CLOSED"
            ),

            (
                dict(action="add", dish_id="D2114"),
                "MULTIPLE_RESTAURANTS"
            )
        ]

        for params, reason in cases:

            with self.subTest(reason=reason):

                status, body = edit(token, **params)

                self.assertEqual(status, 409)
                self.assertEqual(body["detail"], reason)

        # All rejected edits must preserve the cart
        status, current = request(
            "/api/cart",
            token=token
        )

        self.assertEqual(status, 200)
        self.assertEqual(current, original)

        # Clear the cart
        status, cart = edit(token, "clear")

        self.assertEqual(status, 200)
        self.assertEqual(cart["total"], 0)


    # Reject client-supplied prices and invalid quantities
    def test_forged_fields(self):

        token = customer()

        status, _ = edit(
            token,
            "add",
            dish_id="D0001",
            price=1
        )

        self.assertEqual(status, 422)

        status, _ = edit(
            token,
            "add",
            dish_id="D0001",
            quantity=0
        )

        self.assertEqual(status, 422)
