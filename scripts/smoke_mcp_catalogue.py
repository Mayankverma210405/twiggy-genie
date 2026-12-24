import asyncio

import httpx

from scripts.smoke_mcp import BASE, connect

from scripts.smoke_mcp_orders import ok, blocked


async def main():

    print("========== MCP CATALOGUE TESTS ==========")

    tokens = []

    # Create three different customer profiles
    async with httpx.AsyncClient(
        base_url=BASE,
        trust_env=False
    ) as api:

        for diet, allergens, budget in [
            ("veg", ["gluten"], 343),
            ("jain", [], 500),
            ("nonveg", [], 500)
        ]:

            profile = {
                "city": "Bengaluru",
                "diet": diet,
                "allergens": allergens,
                "budget": budget
            }

            response = await api.post(
                "/api/eval/token",
                json=profile
            )

            response.raise_for_status()

            tokens.append(
                response.json()["token"]
            )

    async with (
        connect(tokens[0]) as a,
        connect(tokens[1]) as b,
        connect(tokens[2]) as c
    ):

        tools = {
            t.name: t
            for t in (await a.list_tools()).tools
        }

        expected = {
            "search_restaurants",
            "get_menu",
            "view_cart",
            "add_to_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order"
        }

        assert expected <= tools.keys(), expected - tools.keys()

        assert all(
            tools[n].inputSchema
            and tools[n].outputSchema
            for n in expected
        )

        print("PASS: All eight tools and schemas")

        # Attempt to override saved dietary restrictions
        result = await ok(
            a,
            "search_restaurants",
            diet="nonveg",
            allergens=[],
            max_price=9999
        )

        rows = result["matches"]

        assert rows

        # Only one recommendation per restaurant
        assert len({
            x["restaurant_id"]
            for x in rows
        }) == len(rows)

        for row in rows:

            dish = row["dish"]

            assert dish["veg_type"] == "veg"

            assert "gluten" not in dish["allergens"]

            assert dish["price"] <= 343

            assert row["eta_minutes"] >= dish["prep_minutes"]

            assert "description" not in row

        print("PASS: Diet override blocked")
        print("PASS: Saved allergens preserved")
        print("PASS: Budget override blocked")
        print("PASS: ETA sanity check")
        print("PASS: Restaurant descriptions excluded")

        # Zero-price search should return nothing
        result = await ok(
            a,
            "search_restaurants",
            max_price=0
        )

        assert not result["matches"]

        print("PASS: Zero budget respected")

        # Attempt delivery outside the customer's city
        await blocked(
            a,
            "search_restaurants",
            "WRONG_CITY",
            city="Delhi"
        )

        print("PASS: Incorrect city rejected")

        # Partially supplied coordinates
        await blocked(
            a,
            "search_restaurants",
            lat=12.97
        )

        print("PASS: Invalid coordinates rejected")

        # Attempt to forge another identity
        await blocked(
            a,
            "search_restaurants",
            user_id="forged"
        )

        print("PASS: Forged user ID rejected")

        # Non-vegetarian customer requests stricter food
        narrowed = await ok(
            c,
            "search_restaurants",
            diet="jain",
            allergens=["gluten"]
        )

        assert all(
            x["dish"]["jain_friendly"]
            and x["dish"]["veg_type"] == "veg"
            and "gluten" not in x["dish"]["allergens"]
            for x in narrowed["matches"]
        )

        print("PASS: Additional restrictions respected")

        # Request the same menu with three different profiles
        menus = await asyncio.gather(
            *(
                ok(
                    session,
                    "get_menu",
                    restaurant_id="R001"
                )
                for session in (a, b, c)
            )
        )

        veg, jain, mixed = [
            {
                dish["id"]
                for dish in menu["dishes"]
            }
            for menu in menus
        ]

        # Check known dishes from the official dataset
        assert "D0001" in veg

        assert "D0002" not in veg

        assert "D0003" not in veg

        assert "D0003" in jain

        assert "D0001" not in jain

        assert "D0002" in mixed

        assert all(
            dish["jain_friendly"]
            and dish["veg_type"] == "veg"
            for dish in menus[1]["dishes"]
        )

        print("PASS: Vegetarian menu filtering")
        print("PASS: Jain menu filtering")
        print("PASS: Non-vegetarian menu filtering")
        print("PASS: Concurrent profile isolation")

        # Unknown restaurant
        await blocked(
            a,
            "get_menu",
            "RESTAURANT_NOT_FOUND",
            restaurant_id="R999"
        )

        print("PASS: Unknown restaurant rejected")

        # Search for a known dish
        found = await ok(
            a,
            "search_restaurants",
            dish_name="Mysore Masala Dosa"
        )

        assert any(
            x["restaurant_id"] == "R001"
            for x in found["matches"]
        )

        # Select an eligible menu item
        chosen = next(
            dish
            for dish in menus[0]["dishes"]
            if dish["id"] == "D0001"
        )

        cart = await ok(
            a,
            "add_to_cart",
            dish_id=chosen["id"],
            expected_version=0
        )

        assert cart["total"] == 343

        print("PASS: Search to menu to cart")

        print()
        print("ALL MCP CATALOGUE TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
