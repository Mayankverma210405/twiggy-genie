import unittest

from backend.database.connection import get_connection
from tests.test_auth import request
from tests.test_cart import customer, edit
from tests.test_place import place
from tests.test_tracking import cancel, track


class OrderHistoryTests(unittest.TestCase):
    def setUp(self):
        self.token = customer()

    def order(self):
        status, cart = edit(self.token, "add", dish_id="D0001")
        self.assertEqual(status, 200)
        status, quote = request("/api/orders/preview", {"expected_version": cart["version"]}, self.token)
        self.assertEqual(status, 200)
        status, result = place(self.token, quote["confirmation_id"])
        self.assertEqual(status, 200)
        return result["order_id"]

    def book(self, suffix=""):
        status, result = request("/api/orders" + suffix, token=self.token)
        self.assertEqual(status, 200)
        self.assertNotIn("confirmation_id", str(result))
        self.assertNotIn("address", str(result))
        return result

    def age(self, oid, seconds):
        with get_connection() as conn:
            conn.execute("UPDATE orders SET placed_at = now() - make_interval(secs => %s) WHERE id = %s",
                         (seconds, oid))

    def test_scoped_reads(self):
        self.assertEqual(request("/api/orders")[0], 401)
        self.assertEqual(request("/api/orders/events")[0], 401)
        self.assertEqual(request("/api/orders?before=0", token=self.token)[0], 422)
        other = customer()
        oid = self.order()
        self.assertEqual(cancel(other, oid)[0], 404)
        self.assertEqual(request("/api/orders", token=other)[1]["count"], 0)
        self.assertEqual(self.book("?user_id=forged")["active"][0]["order_id"], oid)

    def test_cancel_only_older_order(self):
        first, second = self.order(), self.order()
        book = self.book()
        self.assertEqual([o["order_id"] for o in book["active"]], [second, first])
        self.assertEqual(book["active_total"], 686)
        self.assertEqual(cancel(self.token, first)[0], 200)
        book = self.book()
        self.assertEqual(book["count"], 2)
        self.assertEqual(book["active_total"], 343)
        self.assertEqual(book["active"][0]["number"], 2)
        self.assertEqual(book["history"][0]["status"], "CANCELLED")
        self.assertEqual(book["history"][0]["order_id"], first)
        self.assertNotEqual(track(self.token, second)[1]["status"], "CANCELLED")

    def test_unwatched_orders_advance(self):
        old, recent = self.order(), self.order()
        self.age(old, 120)
        self.age(recent, 65)
        book = self.book()
        self.assertEqual(book["history"][0]["status"], "DELIVERED")
        self.assertEqual(book["active"][0]["status"], "OUT_FOR_DELIVERY")
        self.assertFalse(book["active"][0]["can_cancel"])
        self.assertEqual(cancel(self.token, recent)[0], 409)

    def test_paging_never_hides_an_active_order(self):
        active = self.order()
        closed = [self.order() for _ in range(7)]
        for oid in closed:
            self.assertEqual(cancel(self.token, oid)[0], 200)
        first = self.book()
        second = self.book("?before=" + str(first["next_before"]))
        for page in (first, second):
            self.assertEqual(page["count"], 8)
            self.assertEqual([row["order_id"] for row in page["active"]], [active])
        self.assertEqual([o["order_id"] for o in first["history"] + second["history"]], closed[::-1])
        self.assertIsNone(second["next_before"])
        self.assertEqual(self.book("?before=1")["history"], [])

    def test_history_interrupts_preview_and_keeps_cart(self):
        def send(version, msg):
            status, result = request("/api/chat", {"message": msg, "version": version}, self.token)
            self.assertEqual(status, 200)
            return result

        send(0, "dosa")
        self.assertTrue(send(1, "option 1")["awaiting_confirmation"])
        history = send(2, "my order history")
        self.assertFalse(history["awaiting_confirmation"])
        self.assertNotIn("place_order", send(3, "yes")["tools"])
        self.assertEqual(self.book()["count"], 0)
        self.assertEqual(request("/api/cart", token=self.token)[1]["total"], 272)

    def test_old_order_lookup_and_unknown_number(self):
        for _ in range(7):
            self.assertEqual(cancel(self.token, self.order())[0], 200)
        for v, (msg, tools, part) in enumerate([
            ("track my first order", ["track_order"], "#1 "),
            ("track order 99", [], "can’t find"),
            ("2", ["track_order"], "#2 "),
            ("show active orders", [], "no active deliveries"),
            ("order history", [], "7 orders"),
        ]):
            status, data = request("/api/chat", {"message": msg, "version": v}, self.token)
            self.assertEqual(status, 200)
            self.assertEqual(data["tools"], tools)
            self.assertIn(part, data["reply"])
