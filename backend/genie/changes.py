"""Propose a named cart change with a version. Applying it does not authorize placement."""
import re

from backend.genie.meals import canonical, matches, dish_term, portion, summary
from backend.genie.selection import NUMBER, number


def command(bot, msg):
    s = re.sub(r"^(?:(?:please|actually|bhai|sorry|can you|could you|no,)[, ]+)+", "", msg)
    s = re.sub(r" (?:please|instead)$", "", s)
    swap = re.fullmatch(r"(?:swap|replace|change|switch) (?:the )?(.+?) (?:with|for|to) (?:the )?(.+)", s)
    hindi = re.fullmatch(r"(.+?) (?:ki|ke) (?:jagah|jgah|badle) (.+?)(?: daal do| kar do| de do| laga do)?", s)
    inverse = re.fullmatch(r"(.+?) instead of (?:the )?(.+)", s)
    if swap or hindi or inverse:
        old, new = (swap or hindi).groups() if not inverse else (inverse[2], inverse[1])
        target = dish_term(bot, new)
        if target:
            return "swap", canonical(old), target
    qty = re.fullmatch(rf"(?:make|set|change) (?:the )?(.+?) (?:to )?({NUMBER})(?: servings?| plates?)?", s)
    hindi_qty = re.fullmatch(rf"(.+?)(?: ko)? ({NUMBER}) kar (?:do|de)", s)
    reverse_qty = re.fullmatch(rf"(?:make (?:it |that )?|just |only )?({NUMBER}) (.+)", s)
    if qty or hindi_qty:
        target, n = (qty or hindi_qty).groups()
        if dish_term(bot, target) and number(n):
            return "set", canonical(target), number(n)
    if reverse_qty and (s.startswith(("make ", "just ", "only ")) or s != msg and msg.startswith(("actually","sorry","no,"))):
        target = dish_term(bot, reverse_qty[2])
        if target and number(reverse_qty[1]):
            return "set", canonical(target), number(reverse_qty[1])
    remove = re.fullmatch(r"(?:remove|drop|delete) (?:the )?(.+?)(?: from (?:the |my )?cart)?", s)
    hindi_remove = re.fullmatch(r"(.+?)(?: ko)? (?:hata|nikaal) do", s)
    if remove or hindi_remove:
        target = canonical((remove or hindi_remove)[1])
        if target not in {"it", "that"}:
            return "remove", target, None
    add = re.fullmatch(r"(?:also add|add|include) (.+?)(?: to (?:the |my )?cart| too| as well)?", s)
    hindi_add = re.fullmatch(r"(.+?) (?:bhi )?(?:add kar do|daal do)", s)
    if add or hindi_add:
        line = portion(bot, (add or hindi_add)[1])
        if line:
            return "add", line["name"], line["quantity"]
    return None


def approved(item, constraints):
    diet = constraints.get("diet")
    return (not set(constraints.get("allergens", [])).intersection(item["allergens"])
            and (diet not in {"veg", "jain"} or item["veg_type"] == "veg")
            and (diet != "jain" or item["jain_friendly"])
            and (diet != "eggetarian" or item["veg_type"] in {"veg", "egg"}))


async def propose(bot, change):
    action, target, value = change
    quote, bot.pending = bot.pending, None
    bot.options = []
    cart = await bot.tool("view_cart")
    if quote and quote.get("cart_version") != cart["version"]:
        return "Your cart changed in another session. Please review it again. Nothing was updated."
    rows = cart["items"]
    if not rows:
        if action == "add":
            from backend.genie.discovery import present, Query
            from backend.genie.intent import Intent
            return await present(bot, Query(Intent("search", value, {
                "dish_name": target, "max_price": bot.budget // value}, total_cap=bot.budget)))
        return "Your cart is empty. Which dish would you like to find?"
    source = None
    if action != "add":
        hits = [item for item in rows if matches(target, item["name"])
                or (target in {"it", "that", "this"} and len(rows) == 1)]
        if len(hits) != 1:
            return f"Which dish should change? Your cart contains {summary(rows)}. Use the full name."
        source = hits[0]
    rid = rows[0]["restaurant_id"]
    proposed = {item["dish_id"]:item.copy() for item in rows}
    args = {"action": action, "expected_version": cart["version"]}
    if source:
        args["dish_id"] = source["dish_id"]
        proposed.pop(source["dish_id"])
    if action == "set":
        args["quantity"] = value
        proposed[source["dish_id"]] = dict(source, quantity=value)
    if action in {"swap", "add"}:
        term = value if action == "swap" else target
        count = source["quantity"] if source else value
        # Ask the authenticated catalogue for eligible replacements including
        # the actual city ETA. Never combine different restaurant IDs.
        f = bot.browse
        limits = {k:f[k] for k in ("allergens", "diet", "max_eta", "min_rating", "max_spice", "min_spice") if k in f}
        result = await bot.tool("search_restaurants", dish_name=term, sort_by="price", **limits)
        match = next((r for r in result["matches"] if r["restaurant_id"] == rid and
                      matches(canonical(term), r["dish"]["name"])), None)
        if not match:
            bot.suggestions = ["Checkout", "View cart"]
            return (f"I couldn’t find eligible {term} at this restaurant. One cart can only use one restaurant. "
                    "I kept your current items. What else should I try?")
        dish = match["dish"]
        key = dish["id"]
        if source and key == source["dish_id"]:
            return "That’s already the selected dish. Nothing changed."
        if key in proposed:
            proposed[key]["quantity"] += count
        else:
            proposed[key] = dict(name=dish["name"], price=dish["price"], quantity=count, dish_id=key)
        if source:
            args["replacement_id"] = key
        else:
            args.update(dish_id=key, quantity=count)
    total = sum(x["quantity"] * x["price"] for x in proposed.values())
    cap = min(bot.limit, bot.browse.get("cap", bot.budget))
    if total > cap and action != "remove":
        return f"That would total ₹{total}, ₹{total-cap} above your ₹{cap} limit. Your cart is unchanged."
    if proposed and action != "remove":
        menu = await bot.tool("get_menu", restaurant_id=rid)
        allowed = {d["id"] for d in menu["dishes"] if approved(d, bot.browse)}
        if not proposed.keys() <= allowed:
            return "The revised cart conflicts with your current restrictions. Nothing changed."
    bot.change = {"args": args, "total": total}
    bot.suggestions = ["Apply change", "Keep cart"]
    body = summary(proposed.values()) or "Empty cart"
    return (f"Proposed cart · {body}\n₹{cart['total']} → ₹{total} total. "
            "Choose ‘Apply change’ to update your cart. You’ll review it before ordering.")


async def apply(bot, plan):
    bot.pending, bot.options = None, []
    # MCP checks the expected version again under the row lock.
    before = await bot.tool("view_cart")
    if before["version"] != plan["args"]["expected_version"]:
        return "Your cart changed after this suggestion. I didn’t apply it. Review your cart again."
    cart = await bot.tool("add_to_cart", **plan["args"])
    bot.remember_item(cart["items"], cart["version"])
    if not cart["items"]:
        bot.limit, bot.quantity, bot.filters, bot.travel = bot.budget, 1, {}, 0
        return "Removed. Your cart is empty."
    if cart["total"] != plan["total"]:
        return "The cart total changed. Check your cart before requesting a fresh checkout."
    return await bot.preview(cart["version"])
