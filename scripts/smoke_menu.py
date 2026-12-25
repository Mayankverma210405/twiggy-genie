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

        search = "search_restaurants"
        assert "spicy" in (await turn("hello I want to"))["reply"]
        for message in ("order something under 500", "show me the menu for options under 500",
                        "I want to see the Meenu"):
            page = await turn(message, search)
            assert "₹499" in page["reply"] and "Rasmalai (Large)" in page["reply"]
            assert "Show more" in page["suggestions"]
        for message in ("have only three options", "I have only three options for me"):
            answer = (await turn(message))["reply"]
            assert "18 restaurants" in answer and "15 more" in answer
        second = await turn("show more", search)
        assert "4–6" in second["reply"] and "₹499" in second["reply"]
        assert "Previous page" in second["suggestions"]
        assert "1–3" in (await turn("previous page", search))["reply"]
        detail = await turn("rasmalai large")
        assert "Option 3" in detail["reply"] and "₹148" in detail["reply"]
        await turn("action number")
        corrected = await turn("also want daabeli large", search)
        assert "spelling" in corrected["reply"] and "Dabeli (Large)" in corrected["reply"]
        page = await turn("the list", search)
        assert "Rasmalai (Large)" in page["reply"] and "₹499" in page["reply"]
        assert not page["awaiting_confirmation"] and (await cart())["items"] == []
        if target != "local":
            print("PASS production menu browsing. Stopped before any cart edit.")
            return
        preview = await turn("fine give me one rasmalai large", "view_cart", "add_to_cart", "preview_order")
        assert preview["awaiting_confirmation"] and preview["review"]["total"] == 148
        repeat = await turn("rasmalai large")
        assert repeat["awaiting_confirmation"] and "already includes" in repeat["reply"]
        await turn("no")
        assert (await cart())["total"] == 148
        print("PASS exact dish selection, one preview, no duplicate and no order")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=TARGETS, default="local")
    asyncio.run(main(parser.parse_args().target))
