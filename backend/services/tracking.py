from psycopg.rows import dict_row

from backend.database.connection import (
    get_connection,
    retry_disconnect
)


# Accelerated lifecycle for demonstration
STAGES = (
    (0, "PLACED"),
    (10, "ACCEPTED"),
    (30, "PREPARING"),
    (60, "OUT_FOR_DELIVERY"),
    (90, "DELIVERED"),
)


# Orders can be cancelled before preparation starts
CANCELLABLE = {"PLACED", "ACCEPTED"}


class OrderNotFound(Exception):
    pass


class TooLateToCancel(Exception):
    pass


def status_at(current, seconds):

    # Cancelled orders never progress
    if current == "CANCELLED":
        return current

    status = current

    reached_current = False

    # Progress through the lifecycle without moving backwards
    for start, stage in STAGES:

        if stage == current:
            reached_current = True

        if reached_current and seconds >= start:
            status = stage

    return status


@retry_disconnect(read_only=False)
def _sync(uid, order_id, cancel=False):

    with get_connection() as conn:

        with conn.cursor(row_factory=dict_row) as cur:

            # Retrieve only the authenticated customer's order
            cur.execute("""
                SELECT
                    id,
                    placed_at,
                    status,
                    quote

                FROM orders

                WHERE user_id = %s
                  AND id = %s

                FOR UPDATE
            """, (uid, order_id))

            row = cur.fetchone()

            if not row:
                raise OrderNotFound()

            # Read database time after obtaining the lock
            cur.execute("""
                SELECT clock_timestamp() AS checked_at
            """)

            checked_at = cur.fetchone()["checked_at"]

            elapsed = (
                checked_at - row["placed_at"]
            ).total_seconds()

            # Determine the current lifecycle stage
            status = status_at(
                row["status"],
                elapsed
            )

            # Apply cancellation only when permitted
            if cancel and status in CANCELLABLE:
                status = "CANCELLED"

            # Avoid unnecessary database writes
            if status != row["status"]:

                cur.execute("""
                    UPDATE orders

                    SET status = %s

                    WHERE user_id = %s
                      AND id = %s
                """, (status, uid, order_id))

            quote = row["quote"]

            return {
                "order_id": row["id"],
                "status": status,
                "placed_at": row["placed_at"],
                "restaurant": quote["restaurant"],
                "items": quote["items"],
                "total": quote["total"],
                "can_cancel": status in CANCELLABLE
            }


# Public tracking service
def track_order(uid, order_id):

    return _sync(uid, order_id)


# Public cancellation service
def cancel_order(uid, order_id):

    order = _sync(
        uid,
        order_id,
        cancel=True
    )

    if order["status"] != "CANCELLED":
        raise TooLateToCancel()

    return order
