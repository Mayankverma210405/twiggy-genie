"""Same-restaurant combinations. Discovery is read-only until an explicit pick."""
import re

from backend.genie.discovery import Query, constrain, describe, option, MORE
from backend.genie.intent import Intent, parse
from backend.genie.phrases import edit_phrase, search_phrase
from backend.genie.selection import NUMBER, number, normalize, explicit_pick


def canonical(s):
    s = re.sub(r"\b(?:dosas|idlis|vadas|parathas|biryanis|rolls|salads|thalis|bowls|brownies)\b",
               lambda m: m[0][:-1], s.strip())
    s = re.sub(r"\b(?:idly|idli sambhar)\b", "idli", s)
    s = re.sub(r"\b(?:daal|dhal)\b", "dal", s)
    s = re.sub(r"\b(?:chawal|chaval)\b", "rice", s)
    s = re.sub(r"\b(?:biriyani|bryani)\b", "biryani", s)
    s = re.sub(r"\bkadhai\b", "kadai", s)
    return " ".join(s.replace("(", " ").replace(")", " ").split())


def matches(term, label):
    return bool(term and f" {term} " in f" {canonical(label.casefold())} ")


def dish_term(bot, text):
    term = canonical(text)
    if not re.fullmatch(r"[a-z ]{2,60}", term):
        return None
    # A variant such as 'dosa large' must name a real variant before search.
    if any(matches(term, v) for v in bot.vocabulary):
        for label in bot.vocabulary:
            if "(" in label and canonical(label) == term:
                return label
        return term
    return None


def portion(bot, part):
    part = re.sub(r"^(?:the |a |an )", "", part.strip())
    m = re.fullmatch(rf"(?:({NUMBER}) (?:plates? (?:of )?|servings? of )?)?(.+)", part)
    if not m:
        return None
    term = dish_term(bot, m[2])
    n = number(m[1]) if m[1] else 1
    if term and 1 <= n <= 999999:
        return {"name": term, "quantity": n}


def split_request(bot, msg):
    """Parse complete lines only. Never silently discard a requested side."""
    if not re.search(r"\b(?:and|aur|plus|with)\b|[+&,]", msg):
        return None
    if re.search(r"\b(?:option|choice|remove|swap|replace|instead|confirm|cancel|yes|ignore|pay|skip|maybe|never)\b", msg):
        return None
    # Separate commas between dishes, while retaining commas before filters.
    s = re.sub(r",\s*(?:and |aur )?(?!(?:and|aur|no|without|under|within|in|up to|below|i|please|veg|jain)\b)(?=[a-z0-9])",
               " and ", msg)
    s = search_phrase(s)
    s = re.sub(r"^(?:(?:get us|we want|we'd like|can you get me|order|add|bring me|i need|show me|i'll have|mujhe) )+", "", s)
    s = re.sub(r" (?:chahiye|de do|dena|la do|please|total|in total)$", "", s)
    s = re.sub(r"\b(?:along with|with|and|aur|plus)\b|[+&]", " and ", s)
    s = " ".join(s.split())
    # Prefix stops a leading serving count being consumed as the order size.
    intent = parse("food " + s, budget=bot.budget)
    if intent.action != "search" or intent.quantity != 1:
        return None
    rest = intent.filters.pop("dish_name", "")
    parts = [p.strip() for p in re.split(r"\band\b", rest) if p.strip()]
    if len(parts) < 2:
        return None
    lines = [portion(bot, p) for p in parts[:4]]
    if not any(lines):
        return None
    if " with " in msg and not all(lines) and " and " not in msg and " aur " not in msg:
        return None
    if len(parts) > 4 or not all(lines):
        return "I need 2–4 menu dishes with clear quantities, or we can choose one dish at a time. Nothing was added."
    if len({x["name"] for x in lines}) != len(lines):
        return "Please combine repeated dishes into one quantity, for example ‘two dosas and one idli’."
    return lines, intent


def summary(rows):
    return " + ".join(f"{x['quantity']} × {x['name']}" for x in rows)


def page(bot, meal):
    bot.meal = meal
    start, offers = meal["start"], meal["offers"]
    visible = offers[start:start + 3]
    count = len(offers)
    noun = "restaurant" if count == 1 else "restaurants"
    text = [describe(bot.browse, bot.option_limit),
            f"{count} matching {noun} · {start+1}–{start+len(visible)} of {count}. Lowest complete totals first."]
    for i, offer in enumerate(visible, 1):
        text.append(f"{i}. {summary(offer['items'])} at {offer['restaurant_name']} — "
                    f"₹{offer['total']} total, {offer['eta_minutes']} min")
    if start + 3 < len(offers):
        bot.suggestions.append("Show more")
    if start:
        bot.suggestions.append("Previous page")
    bot.suggestions.append("Compare options")
    return "\n".join(text + ["Choose an option to review the full cart, or change a dish by name."])


async def find(bot, lines, intent, revise=False):
    bot.options, bot.pending, bot.meal = [], None, None
    bot.result_count, bot.offset = 0, 0
    f = constrain(bot, Query(intent, revise_budget=revise))
    by_restaurant = []
    for line in lines:
        # The lowest eligible price for each line minimizes the complete
        # total at that restaurant. An item cannot consume the whole budget twice.
        criteria = dict(f, dish_name=line["name"], sort_by="price",
                        max_price=bot.option_limit // line["quantity"])
        result = await bot.tool("search_restaurants", **criteria)
        by_restaurant.append({r["restaurant_id"]: option(r) for r in result["matches"]
                              if matches(canonical(line["name"]), r["dish"]["name"])})
    common = set.intersection(*(set(rows) for rows in by_restaurant))
    offers, minimum = [], None
    for rid in sorted(common):
        rows = [result[rid] for result in by_restaurant]
        items = [{"dish_id": r["dish"]["id"], "name": r["dish"]["name"],
                  "quantity": line["quantity"], "price": r["dish"]["price"]}
                 for line, r in zip(lines, rows)]
        if len({item["dish_id"] for item in items}) != len(items):
            continue
        total = sum(item["quantity"] * item["price"] for item in items)
        minimum = total if minimum is None else min(total, minimum)
        if total > bot.option_limit:
            continue
        offers.append(dict(restaurant_name=rows[0]["restaurant_name"], items=items, total=total,
                           restaurant_rating=rows[0].get("restaurant_rating"),
                           eta_minutes=max(r["eta_minutes"] for r in rows),
                           travel=rows[0]["eta_minutes"] - rows[0]["dish"]["prep_minutes"]))
    offers.sort(key=lambda o: (o["total"], o["eta_minutes"], o["restaurant_name"]))
    meal = {"lines": lines, "offers": offers, "start": 0}
    if offers:
        return page(bot, meal)
    bot.meal = meal
    bot.suggestions = ["New search", "View cart"]
    reason = (f"The lowest combined total I found is ₹{minimum}, ₹{minimum-bot.option_limit} over your limit."
              if minimum is not None else "I couldn't match all distinct dishes at one open restaurant with these filters.")
    return (f"{describe(f, bot.option_limit)}\n{summary(lines)}\n{reason} "
            "Nothing was added. Change one dish or quantity, or start a new search.")


async def choose(bot, offer):
    bot.meal = None
    cart = await bot.tool("view_cart")
    if cart["items"]:
        bot.remember_item(cart["items"], cart["version"])
        bot.suggestions = ["View cart", "Checkout"]
        return "Your cart already has items. I haven’t replaced them. Review the current cart before starting a new meal."
    lines = [{"dish_id": item["dish_id"], "quantity": item["quantity"]} for item in offer["items"]]
    cart = await bot.tool("add_to_cart", **lines[0], additional_items=lines[1:], expected_version=cart["version"])
    bot.limit, bot.filters, bot.travel = bot.option_limit, bot.option_filters, offer["travel"]
    # A price change between search and selection must never approve unseen terms.
    if cart["total"] != offer["total"]:
        return "The cart price changed. Check your cart and choose Checkout to review the new total."
    return await bot.preview(cart["version"])


def compare(bot, rows, msg):
    """Use only the displayed page. Recommendations have a stated trade-off."""
    if not rows:
        return None
    if msg in {"which one would get to my door the soonest", "which arrives first", "which will arrive first",
               "which one is quicker", "which is quicker", "quickest delivery", "sabse jaldi kaunsa aayega"}:
        msg = "fastest"
    if msg in {"which one do you recommend", "what do you recommend", "which is better", "your pick",
               "best deal", "best value for money", "kya recommend karoge"}:
        msg = "best value"
    if re.fullmatch(r"(?:which (?:one )?(?:is |has the )?|what's the |sabse )?(?:best rated|highest rated|best rating|top rated)(?: one)?", msg):
        mode = "rating"
    elif re.fullmatch(r"(?:what|which)(?: one| option)? (?:would|do|should) (?:you|i) (?:suggest|recommend|pick|get|choose)|"
                      r"(?:which is |which one is |what's )?(?:best|best value|best option|best one|better)|"
                      r"(?:recommend|suggest|pick) (?:one|for me)|kaunsa (?:best|accha|acha|behtar) hai", msg):
        mode = "value"
    elif re.fullmatch(r"(?:which (?:one |option )?is (?:the )?)?(?:cheapest|cheaper|least expensive|sasta wala|sabse sasta|kaunsa sasta hai|sabse sasta kaunsa hai)(?: one)?", msg):
        mode = "price"
    elif re.fullmatch(r"(?:which (?:one |option )?is (?:the )?)?(?:fastest|quickest|faster|jaldi wala|jaldi aane wala|kaunsa jaldi aayega|sabse jaldi)(?: one)?", msg):
        mode = "eta"
    elif re.fullmatch(r"compare(?: (?:the )?(?:options|both|these|them|all|prices|all three))?|what'?s the difference|compare (?:options? )?[1-3] (?:and|vs|with) (?:option )?[1-3]", msg):
        mode = "compare"
    else:
        return None
    indices = [int(i) for i in re.findall("[1-3]", msg)] or list(range(1, len(rows)+1))
    if max(indices) > len(rows):
        return "I don't have that many choices on this page. Which visible options should I compare?"
    available = {i: rows[i-1] for i in indices if rows[i-1]["total"] <= bot.option_limit}
    if not available:
        return "All the displayed totals exceed your budget. Try fewer servings."
    lowest = min(r["total"] for r in available.values())
    fastest = min(r["eta_minutes"] for r in available.values())
    if mode == "value":
        # No hidden model ranking. The shortlist is relative to the current page.
        keep = [i for i, r in available.items() if r["total"] * 10 <= lowest * 11]
        win = min(keep, key=lambda i: (available[i]["eta_minutes"], available[i]["total"], i))
        head = f"I’d pick option {win}. It’s the quickest shown within 10% of the lowest displayed total."
    elif mode == "rating":
        if any(r.get("restaurant_rating") is None for r in available.values()):
            return "I don't have ratings for every displayed restaurant. Try ‘compare options’."
        top = max(r["restaurant_rating"] for r in available.values())
        available = {i:r for i,r in available.items() if r["restaurant_rating"] == top}
        head = "Highest restaurant rating on this page."
    elif mode == "price":
        available = {i:r for i,r in available.items() if r["total"] == lowest}
        head = "Cheapest on this page."
    elif mode == "eta":
        available = {i:r for i,r in available.items() if r["eta_minutes"] == fastest}
        head = "Fastest estimate on this page."
    else:
        head = "Comparing the displayed choices."
    out = [head]
    for i, r in available.items():
        rate = f" · restaurant {r['restaurant_rating']}/5" if r.get("restaurant_rating") else ""
        extra = r["total"] - lowest
        label = r["dish"]["name"] + " at " if "dish" in r else ""
        verdict = {"eta": " is fastest", "price": " is cheapest"}.get(mode, "")
        out.append(f"Option {i}{verdict} · {label}{r['restaurant_name']} · ₹{r['total']} · {r['eta_minutes']} min{rate}"
                   + (f" · ₹{extra} more" if extra else " · lowest price")
                   + (" · fastest" if r["eta_minutes"] == fastest else ""))
        bot.suggestions.append(f"Option {i}")
    return "\n".join(out)


def single_rows(bot):
    return [dict(r, total=r["dish"]["price"] * bot.quantity) for r in bot.options]


async def follow(bot, meal, msg, question, change):
    """A meal selection is disjoint from both the cart and an approval."""
    offers = meal["offers"]
    start = meal["start"]
    rows = offers[start:start+3]
    lines = meal["lines"]
    if msg in MORE or msg in {"previous page", "go back", "show options", "repeat options", "ok", "okay"}:
        if msg in MORE and start + 3 < len(offers):
            meal["start"] += 3
        elif msg in {"previous page", "go back"}:
            meal["start"] = max(0, start - 3)
        if offers:
            return page(bot, meal)
    rank = re.fullmatch(r"(?:add|choose|pick|select|give me) (?:the )?(cheapest|fastest|quickest)(?: one| option)?", msg)
    if rows and rank:
        metric = "total" if rank[1] == "cheapest" else "eta_minutes"
        best = min(row[metric] for row in rows)
        tied = [row for row in rows if row[metric] == best]
        if len(tied) == 1 and not question:
            return await choose(bot, tied[0])
        msg = rank[1]
    answer = compare(bot, rows, msg)
    if answer:
        bot.meal = meal
        return answer
    if re.search(r"\b(?:option|choice)\b", msg) and re.search(
            r"₹|\b(?:no|without|avoid|free|allergic|within|below|under|up to|jain|vegetarian|veg|eggetarian|gluten|peanuts?|eggs?|dairy|soy|shellfish|min(?:ute)?s?)\b", msg):
        # Never reactivate old IDs after a constraint-bearing selection.
        refined = parse("food " + msg, budget=bot.budget)
        if refined.action == "search":
            refined.filters.pop("dish_name", None)
            refined.quantity = 1
            return await find(bot, lines, refined)
        return "Please repeat the meal with your updated restrictions. Nothing was added."
    pick = explicit_pick(normalize(edit_phrase(msg) or msg))
    if pick and not question and not pick.quantity and 1 <= pick.index <= len(rows):
        return await choose(bot, rows[pick.index-1])
    if pick or re.fullmatch(r"(?:yes|haan|confirm|[1-9]|option.*|make (?:it|that) \w+)", msg):
        bot.meal = meal
        if not rows:
            return "No complete option is available. Which dish should I change?"
        return "Which complete option should I add? Say ‘option 1’ or change a dish by name. Nothing has been ordered."
    if change:
        action, old, value = change
        targets = [i for i, x in enumerate(lines) if matches(old, x["name"])]
        if action == "add" and not targets:
            if len(lines) >= 4:
                bot.meal = meal
                return "I can compare up to four distinct dishes at once. Which one should I replace?"
            targets = [len(lines)]
            lines.append({"name": old, "quantity": 0})
        if len(targets) != 1:
            bot.meal = meal
            return "Which one dish do you mean? " + summary(lines)
        index = targets[0]
        if action == "add":
            lines[index]["quantity"] += value
        elif action == "set":
            lines[index]["quantity"] = value
        elif action == "swap":
            lines[index]["name"] = value
        else:
            lines.pop(index)
        if len({x["name"] for x in lines}) != len(lines):
            return "The revised dishes overlap. Please give a single quantity for each dish."
        f = {k:v for k,v in bot.browse.items() if k not in {"cap","rank"}}
        intent = Intent("search", 1, f, total_cap=bot.option_limit)
        if len(lines) == 1:
            from backend.genie.discovery import present
            intent.quantity = lines[0]["quantity"]
            f["dish_name"] = lines[0]["name"]
            return await present(bot, Query(intent))
        return await find(bot, lines, intent)
    if msg in {"new order", "order again", "new search", "start over", "show menu"}:
        return None
    msg = re.sub(r"^(?:actually )?make it (?=(?:up to|under|below|within|at most) )", "", msg)
    refined = parse(search_phrase(msg), budget=bot.budget)
    if refined.action == "search" and not {"dish_name","cuisine"}.intersection(refined.filters):
        for key in ("min_rating", "min_spice", "max_spice"):
            if key in bot.browse and key not in refined.filters and not (
                key.endswith("spice") and {"min_spice","max_spice"}.intersection(refined.filters)):
                refined.filters[key] = bot.browse[key]
        return await find(bot, lines, refined, revise=bool(re.fullmatch(
            r"(?:up to|under|within|below|at most|my budget is) ₹?\d+", msg)))
    return None
