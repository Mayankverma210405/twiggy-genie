import unittest

from uuid import uuid4

from backend.database.connection import get_connection
from backend.services.tracking import status_at

from tests.test_auth import request
from tests.test_cart import customer, edit
from tests.test_place import place


def track(token, oid):

    return request(
        f"/api/orders/{oid}",
        token=token
    )


def cancel(token, oid):

    return request(
        "/api/orders/cancel",
        data={"order_id": oid},
        token=token
    )


class TrackingTests(unittest.TestCase):

    def prepare(self):

        # Create a fresh customer and order
        token = customer()

        status, cart = edit(
            token,
            "add",
            dish_id="D0001"
        )

        self.assertEqual(status, 200)

        status, preview = request(
            "/api/orders/preview",
            data={
                "expected_version": cart["version"]
            },
            token=token
        )

        self.assertEqual(status, 200)

        status, order = place(
            token,
            preview["confirmation_id"]
        )

        self.assertEqual(status, 200)

        return token, order["order_id"]


    def age(self, oid, seconds):

        # Adjust only the order created by this test
        with get_connection() as conn:

            result = conn.execute("""
                UPDATE orders

                SET placed_at = clock_timestamp()
                    - make_interval(secs => %s)

                WHERE id = %s
            """, (seconds, oid))

            self.assertEqual(result.rowcount, 1)


    def test_boundaries(self):

        scenarios = [
            (0, "PLACED"),
            (9, "PLACED"),
            (10, "ACCEPTED"),
            (30, "PREPARING"),
            (60, "OUT_FOR_DELIVERY"),
            (90, "DELIVERED")
        ]

        for seconds, expected in scenarios:

            self.assertEqual(
                status_at("PLACED", seconds),
                expected
            )

        # Delivered orders cannot move backwards
        self.assertEqual(
            status_at("DELIVERED", 0),
            "DELIVERED"
        )


    def test_lifecycle(self):

        token, oid = self.prepare()

        scenarios = [
            (0, "PLACED"),
            (15, "ACCEPTED"),
            (35, "PREPARING"),
            (65, "OUT_FOR_DELIVERY"),
            (95, "DELIVERED")
        ]

        for seconds, expected in scenarios:

            self.age(oid, seconds)

            status, order = track(token, oid)

            self.assertEqual(status, 200)

            self.assertEqual(
                order["status"],
                expected
            )

            self.assertEqual(order["total"], 343)


    def test_cancel(self):

        token, oid = self.prepare()

        self.age(oid, 15)

        self.assertEqual(
            cancel(token, oid)[1]["status"],
            "CANCELLED"
        )

        # Cancelled orders must never become delivered
        self.age(oid, 100)

        self.assertEqual(
            track(token, oid)[1]["status"],
            "CANCELLED"
        )

        # Repeated cancellation should remain safe
        self.assertEqual(
            cancel(token, oid)[1]["status"],
            "CANCELLED"
        )


    def test_late_cancel(self):

        token, oid = self.prepare()

        # Preparation has already started
        self.age(oid, 35)

        self.assertEqual(
            cancel(token, oid)[0],
            409
        )

        self.assertEqual(
            track(token, oid)[1]["status"],
            "PREPARING"
        )

        # Delivered orders cannot be cancelled
        self.age(oid, 100)

        self.assertEqual(
            cancel(token, oid)[0],
            409
        )


    def test_isolation(self):

        owner, oid = self.prepare()

        other = customer()

        # Another user cannot track this order
        self.assertEqual(
            track(other, oid)[0],
            404
        )

        # Another user cannot cancel this order
        self.assertEqual(
            cancel(other, oid)[0],
            404
        )

        # Unknown order
        self.assertEqual(
            track(owner, str(uuid4()))[0],
            404
        )

        # Missing authentication
        self.assertEqual(
            track(None, oid)[0],
            401
        )

        self.assertEqual(
            cancel(None, oid)[0],
            401
        )

        # Original order remains unaffected
        self.assertNotEqual(
            track(owner, oid)[1]["status"],
            "CANCELLED"
        )
