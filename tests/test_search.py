import json
import unittest

from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError


BASE_URL = "http://127.0.0.1:8000/api/restaurants/search"


# Send a real HTTP request to our running backend
def search(**params):

    query = urlencode(params, doseq=True)

    url = f"{BASE_URL}?{query}"

    try:
        with urlopen(url, timeout=30) as response:
            return response.status, json.load(response)

    except HTTPError as error:
        label = f"GET /api/restaurants/search diet={params.get('diet')}"
        with error:
            if error.code >= 500:
                raise AssertionError(
                    f"{label} returned HTTP {error.code}. Check Uvicorn logs."
                ) from None

            try:
                return error.code, json.load(error)

            except ValueError:
                raise AssertionError(
                    f"{label} returned HTTP {error.code} with invalid JSON"
                ) from None


class SearchTests(unittest.TestCase):

    # Test 1: Original competition request
    def test_spicy_vegetarian(self):

        status, results = search(
            city="Bengaluru",
            diet="veg",
            allergens=["peanut"],
            max_price=299,
            min_spice=4,
            max_eta=30
        )

        self.assertEqual(status, 200)
        self.assertTrue(results)

        for result in results:

            dish = result["dish"]

            self.assertEqual(dish["veg_type"], "veg")
            self.assertLess(dish["price"], 300)
            self.assertGreaterEqual(dish["spice_level"], 4)
            self.assertNotIn("peanut", dish["allergens"])
            self.assertLessEqual(result["eta_minutes"], 30)

    # Test 2: Jain and gluten-free
    def test_jain_gluten_free(self):

        status, results = search(
            city="Delhi",
            diet="jain",
            allergens=["gluten"]
        )

        self.assertEqual(status, 200)
        self.assertTrue(results)

        for result in results:

            dish = result["dish"]

            self.assertTrue(dish["jain_friendly"])
            self.assertEqual(dish["veg_type"], "veg")
            self.assertNotIn("gluten", dish["allergens"])

    # Test 3: Allergy conflict
    def test_egg_allergy(self):

        status, results = search(
            city="Bengaluru",
            diet="nonveg",
            allergens=["egg"],
            dish_name="egg fried rice"
        )

        self.assertEqual(status, 200)
        self.assertEqual(results, [])

    # Test 4: Impossible budget
    def test_low_budget(self):

        status, results = search(
            city="Delhi",
            diet="veg",
            max_price=50
        )

        self.assertEqual(status, 200)
        self.assertEqual(results, [])

    # Test 5: Eggetarian profile
    def test_eggetarian(self):

        status, results = search(
            city="Bengaluru",
            diet="eggetarian",
            dish_name="egg"
        )

        self.assertEqual(status, 200)
        self.assertTrue(results)

        for result in results:
            self.assertIn(
                result["dish"]["veg_type"],
                ["veg", "egg"]
            )

    # Test 6: Missing longitude
    def test_invalid_coordinates(self):

        status, _ = search(
            city="Delhi",
            diet="veg",
            lat=28.6
        )

        self.assertEqual(status, 422)

    # Test 7: Invalid spice range
    def test_invalid_spice(self):

        status, _ = search(
            city="Delhi",
            diet="veg",
            min_spice=5,
            max_spice=2
        )

        self.assertEqual(status, 422)


if __name__ == "__main__":
    unittest.main()
