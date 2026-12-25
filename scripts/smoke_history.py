"""Production defaults to an empty demo. Two simulated orders require explicit opt-in there."""
import argparse
import asyncio
import json

import httpx
from scripts.verify_inspector import TARGETS


async def run(target, simulate):
    async with httpx.AsyncClient(base_url=TARGETS[target], timeout=40, trust_env=False) as api:
        async def login():
            profile = {"diet": "veg", "city": "Bengaluru", "allergens": [], "budget": 1000}
            token = (await api.post("/api/eval/token", json=profile)).raise_for_status().json()["token"]
            return {"Authorization": "Bearer " + token}

        auth = await login()
        version = 0

        async def turn(msg):
            nonlocal version
            r = await api.post("/api/chat", headers=auth, json={"version": version, "message": msg})
            chat = r.raise_for_status().json()
            version += 1
            assert version == chat["version"]
            return chat

        async def book(headers=auth):
            r = await api.get("/api/orders", headers=headers)
            assert "no-store" in r.headers["cache-control"]
            return r.raise_for_status().json()

        async def snapshot(headers):
            async with api.stream("GET", "/api/orders/events", headers=headers) as res:
                res.raise_for_status()
                async for line in res.aiter_lines():
                    if line.startswith("data: "):
                        event = json.loads(line[6:])
                        assert event["type"] == "orders"
                        return event["orders"]
                raise AssertionError("Missing orders event")

        assert (await api.get("/api/orders")).status_code == 401
        assert (await api.get("/api/orders/events")).status_code == 401
        empty = await book()
        assert empty["count"] == 0 and empty == await snapshot(auth)
        assert "haven’t placed" in (await turn("my orders"))["reply"]
        assert "spicy" in (await turn("hellp"))["reply"]
        print("PASS authenticated order list, account stream and empty history")
        if target != "local" and not simulate:
            return

        async def place_one(item, index, total):
            results = await turn(item)
            assert "search_restaurants" in results["tools"]
            preview = await turn("option " + str(index))
            assert preview["awaiting_confirmation"] and preview["review"]["total"] == total
            unsure = await turn("yes?")
            assert unsure["awaiting_confirmation"] and not unsure["tools"]
            placed = await turn("yes")
            assert placed["tools"] == ["place_order"]
            return placed["last_order_id"]

        one = await place_one("dosa", 1, 272)
        another = await turn("place another order")
        assert another["tools"] == ["view_cart"] and another["last_order_id"] == one
        assert not (await turn("yes"))["tools"]
        two = await place_one("dosa", 2, 343)
        assert one != two
        current = await snapshot(auth)
        assert [r["order_id"] for r in current["active"]] == [two, one]
        assert current["active_total"] == 615
        chat = await turn("my orders")
        assert "#1" in chat["reply"] and "#2" in chat["reply"] and "₹615" in chat["reply"]
        assert "Which order number" in (await turn("where is my order?"))["reply"]
        assert (await turn("one"))["reply"].startswith("#1 ")
        assert "2 active" in (await turn("what all is in delivery"))["reply"]
        assert (await turn("track order 1"))["tools"] == ["track_order"]
        assert (await turn("track my second order"))["reply"].startswith("#2 ")
        assert (await turn("cancel my order"))["tools"] == []
        other = await login()
        assert (await snapshot(other))["count"] == 0
        assert (await api.post("/api/orders/cancel", headers=other, json={"order_id": one})).status_code == 404
        print("PASS two independent simulated approvals, account isolation and chat tracking")
        for oid in (two, one):
            r = await api.post("/api/orders/cancel", headers=auth, json={"order_id": oid})
            assert r.raise_for_status().json()["status"] == "CANCELLED"
            after = await book()
            assert after["count"] == 2
            if oid == two:
                assert [o["order_id"] for o in after["active"]] == [one]
                assert after["active_total"] == 272
        assert not after["active"] and len(after["history"]) == 2
        assert await snapshot(auth) == after
        print("PASS cancelling the newest keeps the first active, both records retained")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=TARGETS, default="local")
    parser.add_argument("--simulate-orders", action="store_true", help="Create and cancel two simulated orders")
    args = parser.parse_args()
    asyncio.run(run(args.target, args.simulate_orders))
