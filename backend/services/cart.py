from backend.database.connection import retry_disconnect
from psycopg.rows import dict_row

from backend.database.connection import get_connection


# Retrieve the authenticated customer's shopping cart

@retry_disconnect(read_only=True)
def view_cart(user_id):

    with get_connection() as conn:

        with conn.cursor(row_factory=dict_row) as cur:

            cur.execute("""
                SELECT
                    c.version,
                    i.dish_id,
                    i.quantity,
                    d.name,
                    d.price,
                    d.restaurant_id

                FROM carts c

                LEFT JOIN cart_items i
                    ON i.user_id = c.user_id

                LEFT JOIN dishes d
                    ON d.id = i.dish_id

                WHERE c.user_id = %s

                ORDER BY i.dish_id

            """, (user_id,))

            rows = cur.fetchall()

    # A new customer may not have a cart row yet
    version = rows[0]["version"] if rows else 0

    items = []

    for row in rows:

        if row["dish_id"] is not None:

            row.pop("version")

            items.append(row)

    # Calculate total using trusted database prices
    total = sum(
        item["quantity"] * item["price"]
        for item in items
    )

    return {
        "version": version,
        "items": items,
        "total": total
    }
