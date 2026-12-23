from backend.database.connection import retry_disconnect
from psycopg.rows import dict_row

from backend.database.connection import get_connection
from backend.schemas.catalogue import Menu


@retry_disconnect(read_only=True)
def get_menu(restaurant_id: str) -> Menu | None:

    # Connect to PostgreSQL
    with get_connection() as conn:

        # Return database records as dictionaries
        with conn.cursor(row_factory=dict_row) as cur:

            # Fetch restaurant information
            cur.execute("""
                SELECT
                    id,
                    name,
                    city,
                    cuisine,
                    is_open
                FROM restaurants
                WHERE id = %s
            """, (restaurant_id,))

            restaurant = cur.fetchone()

            # Return None if restaurant does not exist
            if restaurant is None:
                return None

            # Fetch all dishes belonging to this restaurant
            cur.execute("""
                SELECT
                    id,
                    name,
                    veg_type,
                    jain_friendly,
                    spice_level,
                    allergens,
                    price,
                    prep_minutes,
                    rating
                FROM dishes
                WHERE restaurant_id = %s
                ORDER BY id
            """, (restaurant_id,))

            dishes = cur.fetchall()

            # Convert database records into a validated menu
            return Menu(
                **restaurant,
                dishes=dishes
            )
