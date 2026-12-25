"""Exercise chat and order SSE on the local seeded API, including a real simulated order."""
import argparse
import asyncio
import json

import httpx

from scripts.verify_inspector import TARGETS


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=TARGETS, default="local")
    parser.add_argument("--browse-only", action="store_true")
    args = parser.parse_args()
    async with httpx.AsyncClient(base_url=TARGETS[args.target], timeout=55,
                                 trust_env=False) as client:
        async def customer():
            result = await client.post("/api/eval/token", json={
                "diet": "veg", "city": "Bengaluru", "budget": 1000, "allergens": [],
            })
            return {"Authorization": "Bearer " + result.raise_for_status().json()["token"]}

        root = await client.get("/")
        assert root.status_code == 200 and "text/html" in root.headers["content-type"]
        assert (await client.get("/health")).status_code == 200
        owner = await customer()
        path = "/api/chat/stream"
        attempt = {"message": "yes", "version": 0}
        assert (await client.post(path, json=attempt)).status_code == 401

        async def turn(version, text):
            res = await client.post(path, headers=owner, json={"version": version, "message": text})
            assert res.status_code == 200 and "text/event-stream" in res.headers["content-type"]
            assert "confirmation_id" not in res.text and owner["Authorization"][7:] not in res.text
            events = [json.loads(x[6:]) for x in res.text.splitlines() if x.startswith("data: ")]
            assert events[-1]["type"] == "done"
            reply = events[-1]["chat"]
            assert reply["version"] == version + 1
            assert "".join(e["text"] for e in events if e["type"] == "delta") == reply["reply"]
            trace = [e for e in events if e["type"] == "tool"]
            assert [(e["name"], e["phase"]) for e in trace] == [
                (name, phase) for name in reply["tools"] for phase in ("start", "end")]
            assert all(e["ok"] and e["ms"] >= 0 for e in trace if e["phase"] == "end")
            assert (await client.get("/api/chat", headers=owner)).json() == reply
            return reply

        await turn(0, "kuch teekha")
        sweet = await turn(1, "i want sweet")
        assert "Spice 4" not in sweet["reply"] and "Which option" in sweet["reply"]
        await turn(2, "new search")
        search = await turn(3, "Mysore Masala Dosa without gluten")
        assert search["tools"] == ["search_restaurants"]
        if args.target != "local" or args.browse_only:
            cart = await client.get("/api/cart", headers=owner)
            assert not cart.raise_for_status().json()["items"] and not search["last_order_id"]
            print("PASS web root, health, streaming chat, trace, Hinglish, dessert switch and empty cart")
            return
        other = await customer()
        await turn(4, "do kar do")
        preview = await turn(5, "pehla wala")
        assert preview["review"]["items"][0]["quantity"] == 2
        assert preview["awaiting_confirmation"] and not preview["last_order_id"]
        ack = await turn(6, "okiee")
        assert ack["awaiting_confirmation"] and not ack["tools"]
        placed = await turn(7, "yes")
        assert placed["tools"] == ["place_order"]
        assert (await client.post(path, headers=owner, json={**attempt, "version": 7})).status_code == 409
        print("PASS chat stream, trace, Hinglish, approval, duplicate and recovery")

        oid = placed["last_order_id"]
        feed = f"/api/orders/{oid}/events"
        assert (await client.get(feed)).status_code == 401
        assert (await client.get(feed, headers=other)).status_code == 404
        stages = []
        async with asyncio.timeout(24):
            async with client.stream("GET", feed, headers=owner) as res:
                assert "text/event-stream" in res.headers["content-type"]
                async for line in res.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    order = json.loads(line[6:])["order"]
                    assert order["order_id"] == oid
                    stages.append(order["status"])
                    if order["status"] == "ACCEPTED":
                        cancel = await client.post("/api/orders/cancel", headers=owner,
                                                   json={"order_id": oid})
                        assert cancel.json()["status"] == "CANCELLED"
        assert stages == ["PLACED", "ACCEPTED", "CANCELLED"], stages
        assert "CANCELLED" in (await client.get(feed, headers=owner)).text
        print("PASS order stream, identity isolation, acceptance, cancellation and reconnect")


if __name__ == "__main__":
    asyncio.run(main())
