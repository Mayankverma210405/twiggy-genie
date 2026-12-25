import asyncio
import httpx


async def main():

    async with httpx.AsyncClient(
        base_url="http://127.0.0.1:8001",
        trust_env=False,
        timeout=55
    ) as api:

        async def customer():

            r = await api.post(
                "/api/eval/token",
                json={
                    "city": "Bengaluru",
                    "diet": "veg",
                    "allergens": [],
                    "budget": 4000
                }
            )

            r.raise_for_status()

            return {
                "Authorization": "Bearer " + r.json()["token"]
            }

        async def send(headers, version, message):

            return await api.post(
                "/api/chat",
                headers=headers,
                json={
                    "message": message,
                    "version": version
                }
            )

        async def turn(headers, version, message):

            r = await send(headers, version, message)

            assert r.status_code == 200, (
                r.status_code,
                r.text[:120]
            )

            data = r.json()

            assert data["version"] == version + 1

            assert "confirmation_id" not in r.text

            print()
            print("You:", message)
            print("Genie:", data["reply"])
            print("Tools:", data["tools"])

            return data

        print("========== CHAT API TEST ==========")

        # Missing authentication
        assert (await send({}, 0, "yes")).status_code == 401

        print("PASS: Missing authentication rejected")

        # Create two different customers
        a = await customer()
        b = await customer()

        # Attempt to forge customer identity
        bad = await api.post(
            "/api/chat",
            headers=a,
            json={
                "message": "yes",
                "version": 0,
                "user_id": "forged"
            }
        )

        assert bad.status_code == 422

        print("PASS: Forged identity rejected")

        # Begin a conversation
        first = await turn(
            a,
            0,
            "Mysore Masala Dosa without gluten"
        )

        assert first["tools"] == ["search_restaurants"]

        await turn(a, 1, "make it 8")

        preview = await turn(a, 2, "option 1")

        assert preview["awaiting_confirmation"]
        assert not preview["awaiting_second_approval"]
        assert preview["review"]["eta_minutes"] == 17
        assert "confirmation_id" not in str(preview["review"])

        # Verify database-backed conversation recovery
        saved = await api.get("/api/chat", headers=a)

        assert saved.json() == preview

        print("PASS: Conversation recovery")

        # Another customer cannot approve this order
        other = await turn(b, 0, "yes")

        assert not other["tools"]
        assert not other["last_order_id"]

        other_cart = await api.get("/api/cart", headers=b)

        assert not other_cart.json()["items"]

        print("PASS: Customer isolation")

        # Simulate accidental double-click
        pair = await asyncio.gather(
            send(a, 3, "yes"),
            send(a, 3, "yes")
        )

        statuses = sorted(
            r.status_code for r in pair
        )

        print("Concurrent approval responses:", statuses)

        assert statuses == [200, 409]

        second = next(
            r.json()
            for r in pair
            if r.status_code == 200
        )

        assert second["awaiting_confirmation"]
        assert second["awaiting_second_approval"]
        assert not second["last_order_id"]

        assert second["version"] == 4
        assert second["tools"] == ["place_order"]

        assert (await send(a, 3, "yes")).status_code == 409

        print("PASS: Duplicate approval rejected")

        # The final approval still applies after a read-only interruption and refresh.
        reminder = await turn(a, 4, "okiee")
        assert not reminder["tools"] and reminder["awaiting_second_approval"]
        assert (await api.get("/api/chat", headers=a)).json() == reminder

        # Deliberate second confirmation
        result = await turn(a, 5, "yes")
        assert not result["awaiting_second_approval"]

        oid = result["last_order_id"]

        assert oid
        assert not result["awaiting_confirmation"]

        print("PASS: High-value order placed")

        # Replay the old approval
        assert (await send(a, 5, "yes")).status_code == 409

        assert not (await turn(a, 6, "yes"))["tools"]

        print("PASS: Order replay protection")

        print()
        print("========== RESULTS ==========")
        print("ALL CHAT API CHECKS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
