import re


def milder(dishes, item, bot):

    # Locate the original dish
    current = next(
        (d for d in dishes if d["id"] == item["dish_id"]),
        None
    )

    if not current:
        return None

    # Preserve additional conversational restrictions
    f = bot.filters
    diet = f.get("diet")

    allowed = []

    for d in dishes:

        # Replacement must be strictly less spicy
        if d["spice_level"] >= current["spice_level"]:
            continue

        # Respect the complete order budget
        if d["price"] * item["quantity"] > bot.limit:
            continue

        # Preserve requested allergen exclusions
        if set(f.get("allergens", [])).intersection(
            d["allergens"]
        ):
            continue

        # Preserve requested dietary restrictions
        if diet in ("veg", "jain") and d["veg_type"] != "veg":
            continue

        if diet == "jain" and not d["jain_friendly"]:
            continue

        if (
            diet == "eggetarian"
            and d["veg_type"] not in ("veg", "egg")
        ):
            continue

        # Preserve delivery time constraints
        if (
            "max_eta" in f
            and bot.travel + d["prep_minutes"] > f["max_eta"]
        ):
            continue

        allowed.append(d)

    # Prefer higher ratings, then lower prices
    return min(
        allowed,
        key=lambda d: (-d["rating"], d["price"], d["id"]),
        default=None
    )


async def edit_turn(bot, text, intent, quote):

    s = " ".join(
        text.casefold().strip(" .!?").split()
    )

    remove = re.fullmatch(
        r"remove (?:the )?(.+)",
        s
    )

    swap = re.fullmatch(
        r"(?:swap|replace) (?:the )?(.+?) "
        r"(?:for|with) (?:something )?"
        r"(?:less spicy|milder)",
        s
    )

    if not (
        remove
        or swap
        or intent.action == "edit_quantity"
    ):
        return None

    # Never guess which cart the user means
    if not quote:
        return "Can you type checkout so I can show your current cart?"

    if len(quote["items"]) != 1:
        return "I can edit one dish at a time. Which dish do you mean?"

    item = quote["items"][0]

    args = {
        "dish_id": item["dish_id"],
        "expected_version": quote["cart_version"]
    }

    # Verify that the requested dish exists in the preview
    if remove or swap:

        target = (remove or swap)[1]

        if target not in ("it", "that") and not re.search(
            r"\b" + re.escape(target) + r"\b",
            item["name"].casefold()
        ):
            return (
                f"Did you mean {item['name']}? "
                "Type checkout to review it."
            )

    # Remove a dish
    if remove:

        await bot.tool(
            "add_to_cart",
            action="remove",
            **args
        )

        bot.removable = None
        bot.limit = bot.budget
        bot.filters = {}
        bot.travel = 0

        return "Removed. Your cart is empty."

    # Replace a dish in one atomic operation
    if swap:

        menu = await bot.tool(
            "get_menu",
            restaurant_id=quote["restaurant_id"]
        )

        new = milder(menu["dishes"], item, bot)

        if not new:
            return (
                "No eligible milder dish here. "
                "Your cart is unchanged. Try checkout."
            )

        args.update(
            action="swap",
            replacement_id=new["id"]
        )

    else:

        # Handle both increases and decreases
        if intent.quantity * item["price"] > bot.limit:
            return (
                f"That exceeds ₹{bot.limit}. "
                "Type checkout to review the cart."
            )

        if intent.quantity == item["quantity"]:
            return await bot.preview(
                quote["cart_version"]
            )

        args.update(
            action="set",
            quantity=intent.quantity
        )

    # Execute the validated modification
    cart = await bot.tool(
        "add_to_cart",
        **args
    )

    # Always generate a fresh confirmation
    return await bot.preview(cart["version"])
