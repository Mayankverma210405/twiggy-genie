import json

from psycopg.rows import dict_row

from backend.database.connection import get_connection
from backend.services.search import basket_eta
from backend.services.cart_edit import CartError, validate_basket


def locked_quote(cur, uid, expected_version=None):

    # Lock the cart while calculating the order preview
    cur.execute("""
        SELECT
            c.version,
            p.diet,
            p.allergens,
            p.city,
            p.address,
            p.budget

        FROM carts c

        JOIN user_profiles p
            ON p.user_id = c.user_id

        WHERE c.user_id = %s

        FOR UPDATE OF c
        FOR SHARE OF p
    """, (uid,))

    user = cur.fetchone()

    if not user:
        raise CartError("EMPTY_CART")

    # Reject previews based on outdated cart versions
    if (
        expected_version is not None
        and user["version"] != expected_version
    ):
        raise CartError("STALE_CART")

    # Retrieve trusted restaurant and dish information
    cur.execute("""
        SELECT
            i.quantity,
            d.id,
            d.name,
            d.price,
            d.prep_minutes,
            r.lat,
            r.lng,
            d.restaurant_id,
            d.veg_type,
            d.jain_friendly,
            d.allergens,
            r.name AS restaurant,
            r.city,
            r.is_open

        FROM cart_items i

        JOIN dishes d
            ON d.id = i.dish_id

        JOIN restaurants r
            ON r.id = d.restaurant_id

        WHERE i.user_id = %s

        ORDER BY d.id

        FOR SHARE OF d, r
    """, (uid,))

    rows = cur.fetchall()

    if not rows:
        raise CartError("EMPTY_CART")

    quantities = {
        dish["id"]: dish["quantity"]
        for dish in rows
    }

    dishes = {
        dish["id"]: dish
        for dish in rows
    }

    # Recheck all existing server-side guardrails
    total = validate_basket(
        user,
        quantities,
        dishes
    )

    # Construct the exact proposed order
    return {
        "cart_version": user["version"],
        "city": user["city"],
        "address": user["address"],
        "restaurant_id": rows[0]["restaurant_id"],
        "restaurant": rows[0]["restaurant"],
        "items": [
            {
                "dish_id": dish["id"],
                "name": dish["name"],
                "price": dish["price"],
                "quantity": dish["quantity"]
            }
            for dish in rows
        ],
        "eta_minutes": basket_eta(user["city"], rows),
        "location_source": "city_estimate",
        "total": total,
        "requires_second_confirmation": total > 2000
    }


def preview_order(uid, expected_version=None):

    with get_connection() as conn:

        with conn.cursor(row_factory=dict_row) as cur:

            # Generate a validated cart snapshot
            quote = locked_quote(
                cur,
                uid,
                expected_version
            )

            # Store the confirmation inside PostgreSQL
            cur.execute("""
                INSERT INTO order_confirmations (
                    user_id,
                    cart_version,
                    quote
                )

                VALUES (%s, %s, %s::jsonb)

                RETURNING
                    id AS confirmation_id,
                    expires_at
            """, (
                uid,
                quote["cart_version"],
                json.dumps(quote)
            ))

            confirmation = cur.fetchone()

            # Return the preview without placing an order
            return {
                **quote,
                **confirmation
            }
