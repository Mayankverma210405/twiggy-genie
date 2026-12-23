import secrets
import unittest

from tests.test_auth import request


class AccountTests(unittest.TestCase):

    def test_registration_and_login(self):

        credentials = {
            "username": "test_" + secrets.token_hex(6),
            "password": secrets.token_urlsafe(18)
        }

        profile = {
            "diet": "veg",
            "allergens": ["peanut"],
            "city": "Bengaluru",
            "budget": 500,
            "address": "Test address Bengaluru"
        }

        signup = {
            **credentials,
            "profile": profile
        }

        # Create account
        status, result = request(
            "/api/signup",
            data=signup
        )

        self.assertEqual(status, 201)

        token_a = result["token"]

        # Check original profile
        status, user_a = request(
            "/api/me",
            token=token_a
        )

        self.assertEqual(status, 200)

        self.assertEqual(
            user_a["address"],
            profile["address"]
        )

        # Login again
        status, result = request(
            "/api/login",
            data=credentials
        )

        self.assertEqual(status, 200)

        token_b = result["token"]

        self.assertTrue(token_a != token_b)

        # Confirm same identity is restored
        status, user_b = request(
            "/api/me",
            token=token_b
        )

        self.assertEqual(status, 200)

        self.assertEqual(
            user_a["user_id"],
            user_b["user_id"]
        )

        # Verify duplicate signup is rejected
        status, _ = request(
            "/api/signup",
            data=signup
        )

        self.assertEqual(status, 409)

        # Verify incorrect password is rejected
        wrong = dict(
            credentials,
            password=secrets.token_urlsafe(18)
        )

        status, _ = request(
            "/api/login",
            data=wrong
        )

        self.assertEqual(status, 401)


    def test_unauthenticated_cart(self):

        status, _ = request("/api/cart")

        self.assertEqual(status, 401)


    def test_empty_cart(self):

        profile = {
            "diet": "veg",
            "allergens": [],
            "city": "Delhi",
            "budget": 500
        }

        status, result = request(
            "/api/eval/token",
            data=profile
        )

        self.assertEqual(status, 200)

        status, cart = request(
            "/api/cart",
            token=result["token"]
        )

        self.assertEqual(status, 200)
        self.assertEqual(cart["total"], 0)
        self.assertEqual(cart["items"], [])
        self.assertEqual(cart["version"], 0)


    def test_password_validation(self):

        status, result = request(
            "/api/login",
            data={
                "username": "test_user",
                "password": "xyz789"
            }
        )

        self.assertEqual(status, 422)
        self.assertNotIn("xyz789", str(result))
