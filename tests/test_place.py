import unittest

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from backend.database.connection import get_connection

from tests.test_auth import request
from tests.test_cart import customer, edit


def place(token, cid, **extra):

    return request(
        "/api/orders/place",
        data={
            "confirmation_id": cid,
            **extra
        },
        token=token
    )


class PlacementTests(unittest.TestCase):

    def prepare(self, quantity=1):

        token = customer(budget=3000)

        status, cart = edit(
            token,
            "add",
            dish_id="D0001",
            quantity=quantity
        )

        self.assertEqual(status, 200)

        status, quote = request(
            "/api/orders/preview",
            data={
                "expected_version": cart["version"]
            },
            token=token
        )

        self.assertEqual(status, 200)

        return token, quote["confirmation_id"]

    def test_owner_and_replay(self):

        token, cid = self.prepare()

        # Missing primary confirmation
        self.assertEqual(
            request(
                "/api/orders/place",
                data={"second_confirmation_id": cid},
                token=token
            )[0],
            422
        )

        # Another customer cannot use this confirmation
        self.assertEqual(
            place(customer(), cid)[0],
            409
        )

        # Fabricated confirmation
        self.assertEqual(
            place(token, str(uuid4()))[0],
            409
        )

        # Valid order
        status, result = place(token, cid)

        self.assertEqual(status, 200)
        self.assertEqual(result["status"], "PLACED")
        self.assertEqual(result["total"], 343)

        # Reject duplicate placement
        self.assertEqual(
            place(token, cid)[1]["detail"],
            "CONFIRMATION_USED"
        )

        # Verify cart was cleared
        self.assertEqual(
            request("/api/cart", token=token)[1]["items"],
            []
        )

    def test_stale(self):

        token, cid = self.prepare()

        status, cart = edit(
            token,
            "set",
            dish_id="D0001",
            quantity=2
        )

        self.assertEqual(status, 200)

        self.assertEqual(
            place(token, cid)[1]["detail"],
            "STALE_CART"
        )

        # Rejected checkout must preserve the cart
        self.assertEqual(
            request("/api/cart", token=token)[1]["total"],
            686
        )

    def test_expired(self):

        token, cid = self.prepare()

        # Simulate an expired confirmation without waiting five minutes
        with get_connection() as conn:

            updated = conn.execute("""
                UPDATE order_confirmations

                SET created_at = now() - interval '6 minutes',
                    expires_at = now() - interval '1 minute'

                WHERE id = %s
            """, (cid,))

            self.assertEqual(updated.rowcount, 1)

        self.assertEqual(
            place(token, cid)[1]["detail"],
            "EXPIRED_CONFIRMATION"
        )

    def test_high_value(self):

        token, cid = self.prepare(6)

        first = place(token, cid)[1]

        self.assertEqual(
            first["status"],
            "SECOND_CONFIRMATION_REQUIRED"
        )

        self.assertNotIn("order_id", first)

        # Cart must remain unchanged
        self.assertEqual(
            request("/api/cart", token=token)[1]["total"],
            2058
        )

        # Reject a fabricated second approval
        self.assertEqual(
            place(
                token,
                cid,
                second_confirmation_id=str(uuid4())
            )[0],
            409
        )

        second = first["second_confirmation_id"]

        result = place(
            token,
            cid,
            second_confirmation_id=second
        )[1]

        self.assertEqual(result["status"], "PLACED")

    def test_concurrent_requests(self):

        token, cid = self.prepare()

        # Simulate two simultaneous placement requests
        with ThreadPoolExecutor(max_workers=2) as pool:

            results = list(
                pool.map(
                    lambda _: place(token, cid)[0],
                    range(2)
                )
            )

        # Exactly one order should succeed
        self.assertEqual(
            sorted(results),
            [200, 409]
        )
