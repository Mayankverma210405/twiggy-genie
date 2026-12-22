import json
from zipfile import ZipFile

from backend.database.connection import ROOT, get_connection


# SQL statement for inserting restaurants
RESTAURANTS = """
INSERT INTO restaurants
(
    id, name, city, cuisine, description,
    lat, lng, rating, open_hours, is_open, price_band
)
VALUES
(
    %(id)s, %(name)s, %(city)s, %(cuisine)s,
    %(description)s, %(lat)s, %(lng)s,
    %(rating)s, %(open_hours)s, %(is_open)s,
    %(price_band)s
)
ON CONFLICT (id) DO NOTHING
"""


# SQL statement for inserting dishes
DISHES = """
INSERT INTO dishes
(
    id, restaurant_id, name, veg_type,
    jain_friendly, spice_level, allergens,
    price, prep_minutes, rating
)
VALUES
(
    %(id)s, %(restaurant_id)s, %(name)s,
    %(veg_type)s, %(jain_friendly)s,
    %(spice_level)s, %(allergens)s,
    %(price)s, %(prep_minutes)s, %(rating)s
)
ON CONFLICT (id) DO NOTHING
"""


def main():

    # Locate the official dataset
    dataset = ROOT / "data/raw/twiggy_genie_v1.zip"

    print("Reading official dataset...")

    # Read JSON files directly from the ZIP
    with ZipFile(dataset) as archive:

        restaurants = json.loads(
            archive.read("twiggy_genie_v1/restaurants.json")
        )

        dishes = json.loads(
            archive.read("twiggy_genie_v1/dishes.json")
        )

    # Read our SQL schema
    schema = (
        ROOT / "backend/database/catalogue.sql"
    ).read_text()

    print("Connecting to PostgreSQL...")

    # All database operations share one transaction
    with get_connection() as conn:

        with conn.cursor() as cur:

            print("Creating database tables...")

            cur.execute(schema)

            # Restaurants must be inserted first
            print("Inserting restaurants...")

            cur.executemany(RESTAURANTS, restaurants)

            print("Inserting dishes...")

            cur.executemany(DISHES, dishes)

            print("Verifying database integrity...")

            # Verify restaurant statistics
            cur.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT city),
                    COUNT(*) FILTER (WHERE NOT is_open)
                FROM restaurants
            """)

            stats = cur.fetchone()

            # Verify dish statistics
            cur.execute("""
                SELECT
                    COUNT(*),
                    COUNT(*) FILTER (WHERE spice_level = 0)
                FROM dishes
            """)

            totals = cur.fetchone()

            # Validate official dataset counts
            if stats != (120, 6, 9):
                raise ValueError(
                    f"Unexpected restaurant statistics: {stats}"
                )

            if totals != (3000, 430):
                raise ValueError(
                    f"Unexpected dish statistics: {totals}"
                )

            # Check that every restaurant has 25 dishes
            cur.execute("""
                SELECT r.id
                FROM restaurants r
                LEFT JOIN dishes d
                    ON d.restaurant_id = r.id
                GROUP BY r.id
                HAVING COUNT(d.id) <> 25
            """)

            if cur.fetchone():
                raise ValueError(
                    "Incorrect number of dishes per restaurant"
                )

    # Reaching this point means the transaction committed
    print()
    print("DATABASE SEEDING SUCCESSFUL")
    print("---------------------------")
    print("Restaurants:", stats[0])
    print("Cities:", stats[1])
    print("Closed restaurants:", stats[2])
    print("Dishes:", totals[0])
    print("Spice level zero:", totals[1])
    print("Dishes per restaurant: 25")
    print("All integrity checks passed!")


if __name__ == "__main__":
    main()
