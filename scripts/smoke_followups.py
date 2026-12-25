"""Use a fresh profile and the real HTTP chat endpoint. Never send order approval."""
import argparse
import asyncio

import httpx

from scripts.verify_inspector import TARGETS


async def main(target):
    async with httpx.AsyncClient(base_url=TARGETS[target], trust_env=False, timeout=55) as api:
        profile = {"city": "Bengaluru", "budget": 1000, "diet": "veg", "allergens": []}
        r = await api.post("/api/eval/token", json=profile)
        headers = {"Authorization": "Bearer " + r.raise_for_status().json()["token"]}
        version = 0

        async def turn(message, *tools):
            nonlocal version
            res = await api.post("/api/chat", headers=headers, json={"version": version, "message": message})
            data = res.raise_for_status().json()
            version += 1
            assert data["version"] == version
            assert data["tools"] == list(tools), (message, data["tools"])
            assert not data["last_order_id"] and "confirmation_id" not in res.text
            print(f"PASS {version:02} {message!r} -> {data['reply'].splitlines()[0]}")
            return data

        async def cart():
            res = await api.get("/api/cart", headers=headers)
            return res.raise_for_status().json()

        await turn("hello")
        spicy = await turn("like something spicy", "search_restaurants")
        assert "Spice 4" in spicy["reply"] and "Which option" in spicy["reply"]
        assert "option number" in (await turn("yes"))["reply"]
        await turn("can I not know what things are available in", "search_restaurants")
        dosa = await turn("producer give me dosa", "search_restaurants")
        assert "₹272" in dosa["reply"] and "₹343" in dosa["reply"]
        await turn("option")
        await turn("don't option 2 3 servings")
        noisy = await turn("Mount option to with three servings")
        assert "₹1029" in noisy["reply"] and "₹816" in noisy["reply"]
        assert "Did you mean" in (await turn("1"))["reply"]
        await turn("which one is cheapest?")
        over = await turn("option two with three servings")
        assert "₹29 over" in over["reply"] and "₹686" in over["reply"]
        assert "Option 1, 3 servings" in over["suggestions"]
        assert not over["awaiting_confirmation"] and (await cart())["items"] == []
        assert (await api.get("/api/chat", headers=headers)).json() == over
        if target != "local":
            print("PASS public conversation. Stopped before any cart edit.")
            return
        preview = await turn("Option 1, 3 servings", "view_cart", "add_to_cart", "preview_order")
        assert preview["awaiting_confirmation"] and preview["review"]["total"] == 816
        assert (await cart())["items"][0]["quantity"] == 3
        await turn("no")
        assert (await cart())["total"] == 816
        print("PASS one combined choice, verified quote and decline")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=TARGETS, default="local")
    asyncio.run(main(parser.parse_args().target))
