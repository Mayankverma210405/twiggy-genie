import unittest

from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from backend.services import cart_edit as cart
from backend.schemas.cart import CartEdit


class CartCommitTests(unittest.TestCase):

    def test_lost_ack(self):

        edit = CartEdit(
            action="remove",
            dish_id="D0003"
        )

        for outcome in (
            "committed",
            "rolled_back",
            "other_edit"
        ):

            row = {
                "version": 3,
                "budget": 1000,
                "last_edit_id": None
            }

            attempts = []

            @contextmanager
            def connection():

                conn = MagicMock()

                cur = conn.cursor.return_value.__enter__.return_value

                cur.fetchone.return_value = row.copy()

                cur.fetchall.side_effect = [
                    [{"dish_id": "D0003", "quantity": 2}],
                    []
                ]

                attempts.append(cur)

                yield conn

                # Simulate losing the first commit acknowledgement
                if len(attempts) == 1:

                    marker = cur.execute.call_args.args[1][0]

                    if outcome != "rolled_back":

                        row.update(
                            version=4,
                            last_edit_id=(
                                marker
                                if outcome == "committed"
                                else "other"
                            )
                        )

                    raise cart.LostConnection(
                        during_commit=True
                    )

            with (
                self.subTest(outcome=outcome),
                patch.object(
                    cart,
                    "get_connection",
                    connection
                )
            ):

                if outcome == "other_edit":

                    with self.assertRaisesRegex(
                        cart.CartError,
                        "STALE_CART"
                    ):
                        cart.edit_cart("A", edit)

                else:

                    saved = cart.edit_cart("A", edit)

                    self.assertEqual(
                        saved,
                        {
                            "items": [],
                            "version": 4,
                            "total": 0
                        }
                    )

                self.assertEqual(len(attempts), 2)

                writes = [
                    call
                    for cur in attempts
                    for call in cur.execute.call_args_list
                    if "DELETE FROM cart_items" in call.args[0]
                ]

                expected_writes = (
                    2 if outcome == "rolled_back" else 1
                )

                self.assertEqual(
                    len(writes),
                    expected_writes
                )
