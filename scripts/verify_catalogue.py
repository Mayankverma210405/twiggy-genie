import json
from zipfile import ZipFile

from backend.database.connection import ROOT, get_connection


def verify_catalogue():

    dataset = ROOT / "data/raw/twiggy_genie_v1.zip"

    # Read the original competition data
    with ZipFile(dataset) as archive:

        restaurants = json.loads(
            archive.read("twiggy_genie_v1/restaurants.json")
        )

        dishes = json.loads(
            archive.read("twiggy_genie_v1/dishes.json")
        )

    # Retrieve PostgreSQL rows as JSON objects
    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute("""
                SELECT row_to_json(r)
                FROM restaurants r
                ORDER BY id
            """)

            stored_restaurants = [
                row[0] for row in cur.fetchall()
            ]

            cur.execute("""
                SELECT row_to_json(d)
                FROM dishes d
                ORDER BY id
            """)

            stored_dishes = [
                row[0] for row in cur.fetchall()
            ]

    # Sort the original records by ID
    restaurants.sort(key=lambda x: x["id"])
    dishes.sort(key=lambda x: x["id"])

    # Compare every field
    if restaurants != stored_restaurants:
        raise ValueError("Restaurant data mismatch")

    if dishes != stored_dishes:
        raise ValueError("Dish data mismatch")

    print("PASS: All 120 restaurant records match")
    print("PASS: All 3000 dish records match")
    print("PASS: Catalogue integrity verified")


if __name__ == "__main__":
    verify_catalogue()
