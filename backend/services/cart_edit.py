from psycopg.rows import dict_row

from backend.database.connection import (
    get_connection,
    retry_disconnect
)

from backend.services.search import KIND
from backend.schemas.cart import CartEdit


# Custom exception for rejected cart operations
class CartError(ValueError):
    pass


# Construct a proposed basket without changing the database
def propose(old, edit):

    items = old.copy()

    key = edit.dish_id

    if edit.action == "clear":
        return {}

    if edit.action == "add":

        items[key] = (
            items.get(key, 0)
            + (edit.quantity or 1)
        )

    elif key not in items:

        raise CartError("ITEM_NOT_IN_CART")

    elif edit.action == "set":

        items[key] = edit.quantity

    elif edit.action == "remove":

        del items[key]

    else:

        # Preserve quantity during a swap
        count = items.pop(key)

        target = edit.replacement_id

        items[target] = items.get(target, 0) + count

    return items


# Validate a complete proposed basket
def validate_basket(user, items, dishes):

    # Reject dish IDs missing from the catalogue
    if set(items) != set(dishes):
        raise CartError("UNKNOWN_DISH")

    total = 0

    restaurants = set()

    for key, qty in items.items():

        dish = dishes[key]

        # Guardrail 1: Restaurant availability
        if not dish["is_open"]:
            raise CartError("CLOSED")

        # Guardrail 2: Delivery city
        if dish["city"].casefold() != user["city"].casefold():
            raise CartError("WRONG_CITY")

        # Guardrail 3: Dietary restrictions
        if dish["veg_type"] not in KIND[user["diet"]]:
            raise CartError("DIET")

        # Guardrail 4: Jain-specific restrictions
        if (
            user["diet"] == "jain"
            and not dish["jain_friendly"]
        ):
            raise CartError("DIET")

        # Guardrail 5: Allergen restrictions
        if set(user["allergens"]).intersection(
            dish["allergens"]
        ):
            raise CartError("ALLERGEN")

        # Record restaurant ownership
        restaurants.add(dish["restaurant_id"])

        # Calculate server-authoritative total
        total += qty * dish["price"]

    # One restaurant per active cart
    if len(restaurants) > 1:
        raise CartError("MULTIPLE_RESTAURANTS")

    # Guardrail 6: Validate entire cart total
    if total > user["budget"]:
        raise CartError("BUDGET")

    return total


# Modify a cart inside one transaction
@retry_disconnect(read_only=False)
def edit_cart(uid, edit: CartEdit):

    with get_connection() as conn:

        with conn.cursor(row_factory=dict_row) as cur:

            # Create an empty cart if this is the first edit
            cur.execute("""
                INSERT INTO carts (user_id)
                VALUES (%s)
                ON CONFLICT (user_id) DO NOTHING
            """, (uid,))

            # Lock the cart and read current profile restrictions
            cur.execute("""
                SELECT
                    c.version,
                    p.diet,
                    p.allergens,
                    p.city,
                    p.budget

                FROM carts c

                JOIN user_profiles p
                    ON p.user_id = c.user_id

                WHERE c.user_id = %s

                FOR UPDATE OF c
                FOR SHARE OF p

            """, (uid,))

            user = cur.fetchone()

            version = user["version"]

            # Reject edits based on an outdated cart
            if (
                edit.expected_version is not None
                and edit.expected_version != version
            ):
                raise CartError("STALE_CART")

            # Retrieve current cart items
            cur.execute("""
                SELECT dish_id, quantity

                FROM cart_items

                WHERE user_id = %s
            """, (uid,))

            old = {
                row["dish_id"]: row["quantity"]
                for row in cur.fetchall()
            }

            # Construct proposed changes
            items = propose(old, edit)

            # Retrieve trusted dish information
            cur.execute("""
                SELECT
                    d.id,
                    d.name,
                    d.price,
                    d.restaurant_id,
                    d.veg_type,
                    d.jain_friendly,
                    d.allergens,
                    r.is_open,
                    r.city

                FROM dishes d

                JOIN restaurants r
                    ON r.id = d.restaurant_id

                WHERE d.id = ANY(%s::text[])

                ORDER BY d.id

                FOR SHARE OF d, r

            """, (list(items),))

            dishes = {
                row["id"]: row
                for row in cur.fetchall()
            }

            # Validate before modifying stored items
            total = validate_basket(
                user,
                items,
                dishes
            )

            if old != items:

                # Delete removed or replaced dishes
                for key in old.keys() - items.keys():

                    cur.execute("""
                        DELETE FROM cart_items

                        WHERE user_id = %s
                            AND dish_id = %s
                    """, (uid, key))

                # Insert new dishes or update quantities
                for key, qty in items.items():

                    if old.get(key) != qty:

                        cur.execute("""
                            INSERT INTO cart_items (
                                user_id,
                                dish_id,
                                quantity
                            )
                            VALUES (%s, %s, %s)

                            ON CONFLICT (user_id, dish_id)

                            DO UPDATE SET
                                quantity = EXCLUDED.quantity

                        """, (uid, key, qty))

                # Increment version after successful changes
                cur.execute("""
                    UPDATE carts

                    SET version = version + 1

                    WHERE user_id = %s
                """, (uid,))

                version += 1

            # Build the updated cart response
            lines = [

                {
                    "dish_id": key,
                    "quantity": items[key],
                    "price": dish["price"],
                    "name": dish["name"],
                    "restaurant_id": dish["restaurant_id"]
                }

                for key, dish in dishes.items()
            ]

            return {
                "version": version,
                "items": lines,
                "total": total
            }


# Modify a cart inside one transaction
@retry_disconnect(read_only=False)
def edit_cart(uid, edit: CartEdit):

    with get_connection() as conn:

        with conn.cursor(row_factory=dict_row) as cur:

            # Create an empty cart if this is the first edit
            cur.execute("""
                INSERT INTO carts (user_id)
                VALUES (%s)
                ON CONFLICT (user_id) DO NOTHING
            """, (uid,))

            # Lock the cart and read current profile restrictions
            cur.execute("""
                SELECT
                    c.version,
                    p.diet,
                    p.allergens,
                    p.city,
                    p.budget

                FROM carts c

                JOIN user_profiles p
                    ON p.user_id = c.user_id

                WHERE c.user_id = %s

                FOR UPDATE OF c
                FOR SHARE OF p

            """, (uid,))

            user = cur.fetchone()

            version = user["version"]

            # Reject edits based on an outdated cart
            if (
                edit.expected_version is not None
                and edit.expected_version != version
            ):
                raise CartError("STALE_CART")

            # Retrieve current cart items
            cur.execute("""
                SELECT dish_id, quantity

                FROM cart_items

                WHERE user_id = %s
            """, (uid,))

            old = {
                row["dish_id"]: row["quantity"]
                for row in cur.fetchall()
            }

            # Construct proposed changes
            items = propose(old, edit)

            # Retrieve trusted dish information
            cur.execute("""
                SELECT
                    d.id,
                    d.name,
                    d.price,
                    d.restaurant_id,
                    d.veg_type,
                    d.jain_friendly,
                    d.allergens,
                    r.is_open,
                    r.city

                FROM dishes d

                JOIN restaurants r
                    ON r.id = d.restaurant_id

                WHERE d.id = ANY(%s::text[])

                ORDER BY d.id

                FOR SHARE OF d, r

            """, (list(items),))

            dishes = {
                row["id"]: row
                for row in cur.fetchall()
            }

            # Validate before modifying stored items
            total = validate_basket(
                user,
                items,
                dishes
            )

            if old != items:

                # Delete removed or replaced dishes
                for key in old.keys() - items.keys():

                    cur.execute("""
                        DELETE FROM cart_items

                        WHERE user_id = %s
                            AND dish_id = %s
                    """, (uid, key))

                # Insert new dishes or update quantities
                for key, qty in items.items():

                    if old.get(key) != qty:

                        cur.execute("""
                            INSERT INTO cart_items (
                                user_id,
                                dish_id,
                                quantity
                            )
                            VALUES (%s, %s, %s)

                            ON CONFLICT (user_id, dish_id)

                            DO UPDATE SET
                                quantity = EXCLUDED.quantity

                        """, (uid, key, qty))

                # Increment version after successful changes
                cur.execute("""
                    UPDATE carts

                    SET version = version + 1

                    WHERE user_id = %s
                """, (uid,))

                version += 1

            # Build the updated cart response
            lines = [

                {
                    "dish_id": key,
                    "quantity": items[key],
                    "price": dish["price"],
                    "name": dish["name"],
                    "restaurant_id": dish["restaurant_id"]
                }

                for key, dish in dishes.items()
            ]

            return {
                "version": version,
                "items": lines,
                "total": total
            }
