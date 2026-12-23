from uuid import uuid4

from psycopg.rows import dict_row

from backend.database.connection import (
    LostConnection,
    get_connection
)

from backend.services.cart_edit import CartError
from backend.services.checkout import locked_quote


def place_order(
    uid,
    confirmation_id,
    second_confirmation_id=None
):

    # Generate one order ID for this placement attempt
    order_id = uuid4()

    try:

        with get_connection() as conn:

            with conn.cursor(row_factory=dict_row) as cur:

                return _place(
                    cur,
                    uid,
                    confirmation_id,
                    second_confirmation_id,
                    order_id
                )

    except LostConnection as exc:

        if not exc.during_commit:
            raise

        # Recover an order whose commit acknowledgement was lost.
        # Never blindly repeat an order placement.
        with get_connection() as conn:

            with conn.cursor(row_factory=dict_row) as cur:

                cur.execute("""
                    SELECT
                        id AS order_id,
                        status,
                        quote

                    FROM orders

                    WHERE id = %s
                      AND user_id = %s
                      AND confirmation_id = %s
                """, (
                    order_id,
                    uid,
                    confirmation_id
                ))

                saved = cur.fetchone()

        if not saved:
            raise

        return {
            "order_id": saved["order_id"],
            "status": saved["status"],
            "total": saved["quote"]["total"]
        }


def _place(cur, uid, cid, second, order_id):

    # Lock the confirmation to prevent concurrent consumption
    cur.execute("""
        SELECT
            cart_version,
            quote,
            second_id,
            expires_at > clock_timestamp() AS valid

        FROM order_confirmations

        WHERE id = %s
          AND user_id = %s

        FOR UPDATE
    """, (cid, uid))

    preview = cur.fetchone()

    # Reject fabricated or foreign confirmation IDs
    if not preview:
        raise CartError("INVALID_CONFIRMATION")

    # Reject expired confirmations
    if not preview["valid"]:
        raise CartError("EXPIRED_CONFIRMATION")

    # Check whether this confirmation already created an order
    cur.execute("""
        SELECT id
        FROM orders
        WHERE confirmation_id = %s
    """, (cid,))

    if cur.fetchone():
        raise CartError("CONFIRMATION_USED")

    # Lock and revalidate the current cart
    quote = locked_quote(
        cur,
        uid,
        preview["cart_version"]
    )

    # Detect changed prices, quantities, addresses or dishes
    if quote != preview["quote"]:
        raise CartError("QUOTE_CHANGED")

    # High-value orders require a second confirmation
    if quote["total"] > 2000:

        if second is None:

            # Generate a second challenge only after the first approval
            cur.execute("""
                UPDATE order_confirmations

                SET second_id = COALESCE(
                    second_id,
                    gen_random_uuid()
                )

                WHERE id = %s
                  AND user_id = %s
                  AND expires_at > clock_timestamp()

                RETURNING second_id
            """, (cid, uid))

            row = cur.fetchone()

            if not row:
                raise CartError("EXPIRED_CONFIRMATION")

            return {
                "status": "SECOND_CONFIRMATION_REQUIRED",
                "second_confirmation_id": row["second_id"],
                "total": quote["total"]
            }

        # Reject invalid second confirmation IDs
        if (
            not preview["second_id"]
            or second != preview["second_id"]
        ):
            raise CartError("INVALID_SECOND_CONFIRMATION")

    elif second is not None:

        raise CartError("UNEXPECTED_SECOND_CONFIRMATION")

    # Recheck expiration immediately before insertion
    cur.execute("""
        INSERT INTO orders (
            id,
            user_id,
            confirmation_id,
            quote
        )

        SELECT
            %s,
            user_id,
            id,
            quote

        FROM order_confirmations

        WHERE id = %s
          AND user_id = %s
          AND expires_at > clock_timestamp()

        RETURNING id
    """, (
        order_id,
        cid,
        uid
    ))

    if not cur.fetchone():
        raise CartError("EXPIRED_CONFIRMATION")

    # Clear the customer's cart after creating the order
    cur.execute("""
        DELETE FROM cart_items
        WHERE user_id = %s
    """, (uid,))

    # Invalidate all previous cart versions
    cur.execute("""
        UPDATE carts

        SET version = version + 1,
            last_edit_id = NULL

        WHERE user_id = %s
    """, (uid,))

    return {
        "status": "PLACED",
        "order_id": order_id,
        "total": quote["total"]
    }
