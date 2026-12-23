import unittest

from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from psycopg import OperationalError

from backend.database.connection import LostConnection
from backend.services import auth


@contextmanager
def lost_ack():

    # Simulate a database connection and cursor
    conn = MagicMock()

    cur = conn.cursor.return_value.__enter__.return_value

    cur.fetchone.return_value = {
        0: "A",
        "id": "A"
    }

    yield conn

    # Simulate losing the connection during commit
    raise LostConnection(during_commit=True)


class EvalCommitTests(unittest.TestCase):

    def test_lost_ack(self):

        profile = MagicMock(
            diet="veg",
            city="Bengaluru",
            budget=500,
            allergens=[]
        )

        scenarios = (
            {"user_id": "A"},
            None,
            {"user_id": "B"},
            LostConnection(False)
        )

        for result in scenarios:

            with (
                self.subTest(result=result),
                patch.object(
                    auth,
                    "get_connection",
                    side_effect=lost_ack
                ) as db,
                patch.object(
                    auth,
                    "issue_session",
                    return_value="test-token"
                ),
                patch.object(
                    auth,
                    "resolve_token",
                    side_effect=[result]
                ) as check
            ):

                if result == {"user_id": "A"}:

                    self.assertEqual(
                        auth.create_eval_user(profile),
                        "test-token"
                    )

                else:

                    with self.assertRaises(OperationalError):
                        auth.create_eval_user(profile)

                # Verify the original token was checked
                check.assert_called_once_with("test-token")

                # Never repeat the original write transaction
                self.assertEqual(db.call_count, 1)
