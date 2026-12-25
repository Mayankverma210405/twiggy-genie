"""Replay the bilingual limit regression. No approvals or cart changes."""
import argparse
import re

import httpx

from scripts.verify_inspector import TARGETS


def run(target, compare):
    with httpx.Client(base_url=TARGETS[target], trust_env=False, timeout=55) as api:
        profile = {"city": "Bengaluru", "budget": 1000, "diet": "veg", "allergens": []}
        token = api.post("/api/eval/token", json=profile).raise_for_status().json()["token"]
        api.headers["Authorization"] = "Bearer " + token
        version = 0

        def ask(message, expected):
            nonlocal version
            data = api.post("/api/chat", json={"version": version, "message": message}).raise_for_status().json()
            version += 1
            if (data["version"] != version or data["tools"] != expected or data["awaiting_confirmation"]
                    or data["last_order_id"] or data.get("review")):
                raise SystemExit(f"Unexpected tool or chat state on turn {version}")
            if api.get("/api/cart").raise_for_status().json()["items"]:
                raise SystemExit("A read-only turn changed the cart")
            return data["reply"]

        for prompt, cap in [
            ("I have ₹300 and half an hour. Kuch spicy veg dikhao, no peanuts please.", 300),
            ("Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian", 299),
        ]:
            answer = ask(prompt, ["search_restaurants"])
            for text in ("Vegetarian", "Spice 4", f"₹{cap} total", "30 min", "peanut", "matching restaurants"):
                if text not in answer:
                    raise SystemExit(f"Missing {text!r} on turn {version}")
            offers = re.findall(r"^([1-3])\. .*?— ₹(\d+), (\d+) min", answer, re.M)
            if len(offers) != 3 or any(int(price) > cap or int(eta) > 30 for _, price, eta in offers):
                raise SystemExit("Expected three eligible offers within both limits")
            print(f"PASS visible vegetarian, peanut exclusion, spice, ₹{cap} and 30 min filters")
        if compare:
            reply = ask("Which one would get to my door the soonest?", [])
            fastest = min(int(eta) for _, _, eta in offers)
            for i, _, eta in offers:
                if int(eta) == fastest and f"Option {i} is fastest" not in reply:
                    raise SystemExit("Speed comparison failed. Check language provider and agent logs.")
            print("PASS unfamiliar speed comparison, no writes. Provider billing was not inspected.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=TARGETS, default="local")
    parser.add_argument("--compare", action="store_true", help="Also test model-assisted phrasing")
    args = parser.parse_args()
    run(args.target, args.compare)
