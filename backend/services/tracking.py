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

            return public_order(row, status)


def public_order(row, status):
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


HISTORY_PAGE = 6


@retry_disconnect(read_only=True)
def order_book(uid, before=None):
    """One database snapshot per customer. Return all active orders and one history page.

    Sequence numbers are display labels, never authorization. The permanent
    order UUID and authenticated owner still identify every mutation.
    """
    with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            WITH owned AS (
                SELECT id, status, placed_at,
                       row_number() OVER (ORDER BY placed_at, id) AS number,
                       status NOT IN ('DELIVERED', 'CANCELLED')
                         AND placed_at > statement_timestamp() - make_interval(secs => %s) AS active
                FROM orders WHERE user_id = %s
            ), visible AS (
                SELECT * FROM owned WHERE active
                UNION ALL
                (SELECT * FROM owned WHERE NOT active
                    AND number < COALESCE(%s::bigint, 9223372036854775807)
                 ORDER BY number DESC LIMIT %s)
            )
            SELECT v.*, o.quote, statement_timestamp() AS checked_at,
                   summary.total AS order_count
            FROM (SELECT count(*) AS total FROM owned) summary
            LEFT JOIN visible v ON TRUE
            LEFT JOIN orders o ON v.id = o.id AND o.user_id = %s
            ORDER BY v.number DESC
        """, (STAGES[-1][0], uid, before, HISTORY_PAGE + 1, uid))
        rows = cur.fetchall()

    active, history = [], []
    for row in rows:
        if row["id"] is None:
            continue
        elapsed = (row["checked_at"] - row["placed_at"]).total_seconds()
        status = status_at(row["status"], elapsed)
        target = active if row["active"] else history
        target.append({"number": row["number"], **public_order(row, status)})
    return {
        "count": rows[0]["order_count"] if rows else 0,
        "active": active,
        "active_total": sum(order["total"] for order in active),
        "history": history[:HISTORY_PAGE],
        "next_before": history[HISTORY_PAGE - 1]["number"] if len(history) > HISTORY_PAGE else None,
    }
