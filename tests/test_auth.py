import json
import unittest

from urllib.request import Request, urlopen
from urllib.error import HTTPError


BASE = "http://127.0.0.1:8000"


PROFILE = {
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
}


def request(path, data=None, token=None):

    headers = {}

    if token:
        headers["Authorization"] = f"Bearer {token}"

    body = None

    if data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode()

    req = Request(
        BASE + path,
        data=body,
        headers=headers
    )

    try:
        with urlopen(req, timeout=30) as response:
            return response.status, json.load(response)

    except HTTPError as error:
        label = f"{req.get_method()} {path} diet={(data or {}).get('diet')}"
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


class AuthTests(unittest.TestCase):

    def create_user(self, profile):

        status, result = request(
            "/api/eval/token",
            data=profile
        )

        self.assertEqual(status, 200)
        self.assertEqual(set(result), {"token"})
        self.assertTrue(result["token"])

        return result["token"]


    def test_profile_round_trip(self):

        token = self.create_user(PROFILE)

        status, user = request("/api/me", token=token)

        self.assertEqual(status, 200)
        self.assertEqual(user["diet"], "veg")
        self.assertEqual(user["budget"], 500)
        self.assertEqual(user["city"], "Bengaluru")
        self.assertEqual(user["allergens"], ["peanut"])


    def test_fresh_user_isolation(self):

        token_a = self.create_user(PROFILE)
        token_b = self.create_user(PROFILE)

        self.assertTrue(token_a != token_b)

        status_a, user_a = request("/api/me", token=token_a)
        status_b, user_b = request("/api/me", token=token_b)

        self.assertEqual(status_a, 200)
        self.assertEqual(status_b, 200)

        self.assertNotEqual(
            user_a["user_id"],
            user_b["user_id"]
        )


    def test_missing_token(self):

        status, _ = request("/api/me")

        self.assertEqual(status, 401)


    def test_invalid_token(self):

        status, _ = request(
            "/api/me",
            token="invalid-test-token"
        )

        self.assertEqual(status, 401)


    def test_invalid_diet(self):

        profile = dict(PROFILE, diet="unknown")

        status, _ = request(
            "/api/eval/token",
            data=profile
        )

        self.assertEqual(status, 422)


    def test_all_four_diets(self):

        for diet in ["veg", "jain", "eggetarian", "nonveg"]:

            profile = dict(PROFILE, diet=diet)

            token = self.create_user(profile)

            status, user = request(
                "/api/me",
                token=token
            )

            self.assertEqual(status, 200)
            self.assertEqual(user["diet"], diet)


if __name__ == "__main__":
    unittest.main()
