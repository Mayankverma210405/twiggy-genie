"""Account-scoped read intents. Never infer consent to pay or cancel."""
import re

from backend.genie.intent import NUMBERS

NEW = re.compile(
    r"(?:(?:can i|i want to|i'd like to|please|let me) )?(?:(?:place|make|start) )?"
    r"(?:another order|a new order|new order|a second order|one more order|order (?:again|something else))"
    r"(?: please)?"
)
HISTORY = re.compile(
    r"(?:(?:please )?(?:show|list|view|check|track|see|tell me|show me|can i see|can you show me) )?"
    r"(?:(?:all|both) )?(?:of )?(?:my |the )?(?:past |recent |previous |all )?"
    r"(?:orders|order history|order list|purchases|deliveries)|"
    r"(?:what (?:did i|have i) order(?:ed)?|how many orders (?:did i place|have i placed)|mere orders(?: dikhao)?)"
)
ACTIVE = re.compile(
    r"(?:(?:show|show me|track|check|list|where are|what are|how many) )?(?:all )?(?:my |the )?"
    r"(?:(?:open|current|pending|ongoing|active|live) (?:orders|deliveries)|orders in progress)"
    r"|(?:what(?: all)?(?:'s| is)(?: still)? (?:in delivery|on the way)|what orders are active|"
    r"where are my orders|track both|how many orders are active|what is out for delivery|"
    r"what(?: all)? (?:is|are) (?:being delivered|in transit)|mere orders? kaha(?:n)? hai)"
)
SINGLE = re.compile(
    r"(?:(?:where is|where's|track|check|show|status of|what is the status of) )?(?:my |the )?"
    r"(?:(?P<which>first|second|third|last|latest|most recent|previous) order|"
    r"order(?: status)?(?: (?:number )?#?(?P<num>[1-9][0-9]{0,8}|one|two|three))?)"
)
CANCEL = re.compile(r"cancel (?:my |the )?(?:(?:first|second|last|latest) )?orders?(?: #?\d+)?")
STAGE = {"PLACED": "awaiting acceptance", "ACCEPTED": "accepted", "PREPARING": "being prepared",
         "OUT_FOR_DELIVERY": "out for delivery", "DELIVERED": "delivered", "CANCELLED": "cancelled"}


def line(number, order):
    food = ", ".join(f"{item['quantity']} × {item['name']}" for item in order["items"])
    return f"#{number} · {order['restaurant']} — {food} · ₹{order['total']} · {STAGE[order['status']]}"


async def order_turn(bot, msg, previous):
    msg = msg.replace("’", "'")
    if previous == "track_number" and re.fullmatch(r"#?[1-9][0-9]{0,8}|one|two|three", msg):
        msg = "track order " + msg
    if NEW.fullmatch(msg):
        bot.options, bot.pending = [], None
        basket = await bot.tool("view_cart")
        if basket["items"]:
            bot.question = "cart"
            bot.suggestions = ["View cart", "Checkout"]
            return "Your cart still has items. Would you like to review it before starting another order?"
        bot.quantity, bot.offset = 1, 0
        bot.browse = {k: v for k, v in bot.browse.items() if k in {"diet", "allergens"}}
        bot.suggestions = ["Show menu", "Something spicy", "My orders"]
        return "What would you like for your next order? You can still track previous orders in Your orders."

    specific = SINGLE.fullmatch(msg)
    history, active, cancel = HISTORY.fullmatch(msg), ACTIVE.fullmatch(msg), CANCEL.fullmatch(msg)
    if not (specific or history or active or cancel):
        return None
    # Do not let a later 'yes' approve a previous quote after changing topics.
    had_preview = bool(bot.pending)
    bot.pending, bot.options = None, []
    if bot.order_lookup is None:
        return "Open Your orders in the web app to see all deliveries."
    number = None
    if specific:
        token = specific["num"]
        if token:
            number = int(token) if token.isdigit() else NUMBERS[token]
        else:
            number = {"first": 1, "second": 2, "third": 3}.get(specific["which"])
    book = await bot.order_lookup(number + 1 if number else None)
    total = book["count"]
    if not total:
        bot.question = "browse"
        bot.suggestions = ["View cart", "Show menu"]
        return "You haven’t placed an order on this account yet. Would you like to see the menu?"
    rows = book["active"]
    recent = sorted(rows + book["history"], key=lambda row: -row["number"])
    if specific:
        if specific["which"] == "previous":
            number = total - 1
        if number is None and (specific["which"] or len(rows) < 2):
            number = rows[0]["number"] if rows and not specific["which"] else total
        if number is not None:
            match = next((row for row in recent if row["number"] == number), None)
            if not match:
                bot.question = "track_number"
                return "I can’t find that order on your account. Which order number should I check?"
            result = await bot.tool("track_order", order_id=str(match["order_id"]))
            bot.suggestions = ["My orders", "Place another order"]
            if had_preview:
                bot.suggestions = ["Checkout", "My orders"]
                return line(number, result) + "\nYour cart is unchanged. Choose Checkout for a fresh preview."
            return line(number, result)

    count = len(rows)
    lines = [f"{total} order{'s' if total != 1 else ''} · {count} active · ₹{book['active_total']} in progress"]
    shown = recent if history else rows
    lines.extend(line(row["number"], row) for row in shown[:6])
    if cancel:
        lines.append("Nothing was cancelled. Use Cancel order on the exact delivery in Your orders and confirm.")
    elif specific:
        bot.question = "track_number"
        lines.append("Which order number should I track?")
    elif len(shown) > 6 or (history and book["next_before"]):
        lines.append("Open Your orders for the full history.")
    elif not shown:
        lines.append("There are no active deliveries.")
    if had_preview:
        lines.append("Your cart is unchanged. Choose Checkout for a fresh preview.")
    bot.suggestions = [f"Track order {row['number']}" for row in rows[:2]]
    bot.suggestions.append("Checkout" if had_preview else "Place another order")
    return "\n".join(lines)
