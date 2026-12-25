"""Read-only conversation decisions. No permission to edit or place an order."""
import json
import re
from dataclasses import dataclass

from backend.genie import menu
from backend.genie.intent import parse, Intent
from backend.genie.phrases import search_phrase, BROWSE

DIETS = ("jain", "veg", "eggetarian", "nonveg")
TITLES = {"veg": "Vegetarian", "jain": "Jain", "eggetarian": "Eggetarian"}
# Non-catalogue food terms are searchable too. Never invent matches.
FOOD_WORDS = {"burger", "momo", "pizza", "sandwich", "sushi", "pasta", "ramen",
              "biryani", "paneer", "dosa", "rice", "noodles", "salad", "chicken",
              "fried rice", "masala dosa", "mysore masala dosa", "egg fried rice"}
MORE = {"more", "show more", "more options", "anything else", "kuch aur dikhao",
        "show alternatives", "other options", "something else", "next"}
CLEAR = {"forget that", "start over", "new search", "reset search", "clear search"}


@dataclass
class Query:
    intent: Intent
    count: bool = False
    usual: bool = False
    rank: str = ""
    refine: bool = False
    corrected: bool = False
    revise_budget: bool = False


def clean(text):
    return " ".join(text.casefold().strip(' .!?"“”').split())


def unsupported_exclusion(msg):
    # Be conservative with explicit exclusions outside the catalogue taxonomy.
    # Never let the language model silently discard an unknown allergy.
    if msg in {"no", "no thanks", "no thank you", "no more", "no problem", "no worries"}:
        return False
    supported = r"(?:peanuts?|tree nuts?|dairy|eggs?|soy|gluten|shellfish)"
    # A known first item does not make an unknown second exclusion safe.
    if re.search(r"\b(?:no|without|allergic to) " + supported +
                 r"\b(?:\s*,?\s+(?:and|or|aur|ya)\s+|\s*[/&+]\s*|,\s*(?=(?:sesame|onions?|garlic|mustard|nuts?|milk|lactose|almonds?|cashews?|fish)\b))"
                 r"(?!(?:no|without|allergic to|under|in|within|up to|less|not|mild|spicy|veg|jain|please)\b|\d)", msg):
        return True
    stripped = re.sub(r"\b(?:no|without|allergic to) " + supported + r"\b", " ", msg)
    stripped = re.sub(r"\b" + supported + r"[ -]free\b", " ", stripped)
    return bool(re.search(r"\b(?:no |without |allergic to |\w+[ -]free\b|vegan\b|allerg(?:y|ies|ic)\b|intoleran(?:ce|t)\b)", stripped))


def query(bot, text):
    """Handle unambiguous searches, including while options are displayed."""
    msg = clean(text)
    if re.search(r"\b(?:yes|confirm|cancel|place|remove|swap|replace|checkout|pay|ignore|instead of)\b", msg):
        return None
    msg = search_phrase(msg)
    msg = re.sub(r"^(?:actually )?make it (?=(?:up to|under|below|within|at most) )", "", msg)
    # A trailing "in" is common in unfinished dictation. If a location
    # follows it, only drop the authenticated city, never substitute another.
    city = bot.profile.get("city", "").casefold()
    if city and msg.endswith(" in " + city):
        msg = search_phrase(msg.removesuffix(" in " + city))
    if BROWSE.fullmatch(msg):
        return Query(Intent("search", 1, {"max_price": bot.budget}))
    count = msg.startswith("how many ")
    usual = bool(re.search(r"\bmy (?:usual|favou?rite)\b", msg))
    msg = re.sub(r"\b(?:my (?:usual|favou?rite)|from somewhere fast)\b", " ", msg)
    msg = re.sub(r"^(?:actually |instead |please )+", "", msg.strip())
    msg = re.sub(r"^(?:how many |(?:do )?(?:u|you) have |is there |can i get |"
                 r"what(?:'s| is) available |(?:show|find|suggest|recommend|list|search)(?: me)?(?: for)? )", "", msg)
    msg = re.sub(r" (?:are there|available|instead|please|dikhao|hai|chahiye)$", "", msg)
    msg = re.sub(r"\b(?:bryani|biriyani|biryanis)\b", "biryani", msg)
    msg = re.sub(r"\b(burger|momo|pizza)s\b", r"\1", msg)
    rank = ""
    if re.search(r"\b(?:fastest|quickest|fast delivery|somewhere fast|jaldi)\b", clean(text)):
        rank = "eta"
        msg = re.sub(r"\b(?:fastest|quickest|fast delivery|jaldi)\b", " ", msg)
    elif re.search(r"\b(?:cheapest|lowest price)\b", msg):
        rank = "price"
        msg = re.sub(r"\b(?:cheapest|lowest price)\b", " ", msg)
    if rank and not msg.strip() and clean(text).startswith(("show ", "list ", "find ")):
        msg = "food"
    if bot.options and not msg.strip() and rank:
        return None  # A choice between the displayed options.
    intent = parse(msg, budget=bot.budget)
    if intent.action == "clarify" and (usual or rank) and msg.strip() in {"", "food", "dinner", "order", "order dinner", "something"}:
        intent = Intent("search", 1, {"max_price": bot.budget})
    if intent.action != "search":
        return None
    f = intent.filters
    name = f.get("dish_name", "")
    corrected = False
    if name:
        actual, corrected = menu.resolve(name, bot.vocabulary)
        if actual:
            name = f["dish_name"] = actual
        # Keep parsed constraints. Discard a stray vocative only for an
        # explicit read-only request ending in an actual catalogue dish.
        noise = re.fullmatch(r"([a-z]{3,20}) give me (.+)", name)
        if noise and noise[1] not in {"never", "not", "dont", "avoid", "except", "allergy", "allergic",
                                      "vegan", "without", "only", "skip", "remove", "cancel", "ignore"}:
            if any(f" {noise[2]} " in f" {dish} " for dish in bot.vocabulary):
                name = f["dish_name"] = noise[2]
        known = name in FOOD_WORDS or any(
            f" {name} " in f" {dish} " for dish in bot.vocabulary
        )
        direct = re.match(r"^(?:(?:do )?(?:u|you) have|i want|can i get|is there|show me) ", clean(text))
        if (direct and re.fullmatch(r"[a-z]{3,25}", name)
                and name not in {"something", "anything", "nothing", "help", "options", "more", "that", "it"}):
            known = True
        if not known or usual:
            return None
    elif not (usual or rank or set(f) - {"max_price"} or re.search(r"\d", msg)):
        return None
    # "Under 200" narrows a previous dish. "List something spicy" opens
    # a new discovery request even if a menu was displayed.
    refine = not (usual or name or f.get("cuisine") or "something" in msg.split() or
                  re.search(r"\b(?:something|anything|list|dinner|lunch|breakfast)\b", text, re.I))
    # Only an explicit, stand-alone revision may raise a previous chat cap.
    # The account ceiling is still applied by both discovery and commerce.
    revision = re.fullmatch(r"(?:actually )?(?:make it )?"
                            r"(?:under|up to|within|below|at most|budget(?: is)?|my budget is) "
                            r"(?:₹\s*|rs\.? *)?\d+(?: rupees?| rs)?", clean(text))
    return Query(intent, count, usual, rank, refine, corrected, bool(revision))


def model_context(bot):
    # Data-only view, no history, raw menu, credentials, addresses or IDs.
    active = bot.browse
    city = (bot.profile.get("city") or "").strip().casefold()
    if city not in {"delhi", "mumbai", "bengaluru", "chennai", "hyderabad", "pune"}:
        city = None
    details = []
    for row in bot.options[:3]:
        dish = row["dish"]
        base = dish["name"].split(" (")[0].casefold()
        full = dish["name"].casefold()
        details.append({"dish": full if full in bot.vocabulary else base if base in bot.vocabulary else None,
                        "price": dish["price"], "eta": row["eta_minutes"]})
    return json.dumps({
        "city": city, "diet": active.get("diet", bot.profile.get("diet")),
        "avoid": active.get("allergens", bot.profile.get("allergens", [])),
        "budget": active.get("cap", bot.budget), "quantity": bot.quantity,
        "max_eta": active.get("max_eta"), "min_spice": active.get("min_spice"),
        "max_spice": active.get("max_spice"), "options_shown": len(bot.options), "options": details,
        "matching_restaurants": bot.result_count if bot.options else 0,
        "cart_items": bot.cart_size, "awaiting_review": bool(bot.pending)
    }, ensure_ascii=True)


def option(row):
    # No raw restaurant descriptions. Only persist what the next turn uses.
    return {
        "dish": {k: row["dish"][k] for k in ("id", "name", "price", "prep_minutes", "spice_level", "rating")
                 if k in row["dish"]},
        **{k: row[k] for k in ("restaurant_id", "restaurant_name", "eta_minutes", "restaurant_rating") if k in row}
    }


def constrain(bot, q):
    prev = bot.browse
    f = q.intent.filters.copy()
    n = q.intent.quantity
    # Do not reconstruct an order limit from a rounded per-serving ceiling.
    # On pagination, the stored ceiling may also refer to a previous quantity.
    total = q.intent.total_cap
    if total is None:
        total = prev.get("cap", f["max_price"] * n)
    cap = min(bot.budget, total)
    if not q.revise_budget:
        cap = min(cap, prev.get("cap", bot.budget))
    if q.refine and prev:
        for key in ("dish_name", "cuisine"):
            if key in prev:
                f.setdefault(key, prev[key])
        if n == 1:
            n = bot.quantity
    diets = [d for d in (bot.profile.get("diet"), prev.get("diet"), f.get("diet")) if d]
    if diets:
        f["diet"] = min(diets, key=DIETS.index)
    excluded = set().union(*(x.get("allergens", []) for x in (bot.profile, prev, f)))
    if excluded:
        f["allergens"] = sorted(excluded)
    if "max_eta" in prev:
        f["max_eta"] = min(prev["max_eta"], f.get("max_eta", prev["max_eta"]))
    if q.refine and "min_rating" in prev:
        f.setdefault("min_rating", prev["min_rating"])
    # Keep taste while narrowing a search. An explicit switch from an
    # open-ended craving to a specific dish starts a fresh taste preference.
    inherit_spice = q.refine or not (f.get("dish_name") or f.get("cuisine"))
    if inherit_spice and "min_spice" not in f and "max_spice" not in f:
        for key in ("min_spice", "max_spice"):
            if key in prev:
                f[key] = prev[key]
    f["max_price"] = cap // n
    bot.browse = dict(f, cap=cap, rank=q.rank or (prev.get("rank", "") if q.refine else ""))
    bot.quantity = n
    bot.option_limit = cap
    bot.option_filters = f
    return f


def describe(f, cap):
    parts = []
    if f.get("diet") in TITLES:
        parts.append(TITLES[f["diet"]])
    if "min_spice" in f:
        parts.append(f"Spice {f['min_spice']}–5/5")
    if "max_spice" in f:
        parts.append(f"Spice up to {f['max_spice']}/5")
    if "min_rating" in f:
        threshold = f["min_rating"]
        sign = ">" if threshold > round(threshold, 2) else "≥"
        parts.append(f"Restaurant rating {sign} {threshold:g}/5")
    parts.append(f"Up to ₹{cap} total")
    if "max_eta" in f:
        parts.append(f"ETA up to {f['max_eta']} min")
    if f.get("allergens"):
        names = ", ".join(x.replace("_", " ") for x in f["allergens"])
        parts.append("Excluding dishes that list " + names)
    return " · ".join(parts)


async def present(bot, q, *, more=False, previous=False):
    # A new search revokes any pending chat approval. Never change the cart.
    bot.pending = None
    bot.options = []
    if not more and not previous:
        bot.offset = 0
    f = constrain(bot, q)
    city = bot.profile.get("city") or "your city"
    if q.usual:
        if not bot.usual:
            return (f"I don’t have a repeat order to use in {city} yet. "
                    "Which dish do you usually get?\n" + describe(f, bot.option_limit))
        f["dish_name"] = bot.usual
        bot.browse["dish_name"] = bot.usual
    target = f.get("dish_name") or f.get("cuisine") or "food"
    if len(target) > 60 or not re.fullmatch(r"[\w &()'-]+", target):
        target = "that request"
    summary = describe(f, bot.option_limit)
    if q.corrected:
        summary += f"\nI searched for “{target}”. Check the spelling before choosing."
    if bot.emit:
        bot.emit({"type": "delta", "text": summary + "\n"})
    rank = bot.browse.get("rank")
    ordering = {"sort_by": rank} if rank else {}
    result = await bot.tool("search_restaurants", **f, **ordering)
    rows = result["matches"]
    if rank == "eta":
        rows = sorted(rows, key=lambda r: r["eta_minutes"])
    elif rank == "price":
        rows = sorted(rows, key=lambda r: r["dish"]["price"])
    total = len(rows)
    bot.result_count = total
    offset = bot.offset + 3 if more else max(0, bot.offset - 3) if previous else 0
    if offset >= total:
        offset = 0
    bot.offset = offset
    bot.options = [option(row) for row in rows[offset:offset + 3]]
    if not total:
        head = f"I found no matches for {target} at open restaurants in {city}."
        if q.count:
            head = f"0 matching restaurants for {target} in {city}."
        # A second, read-only search drops only the dish/cuisine. Its rows
        # never replace the requested options or become selectable by accident.
        if "dish_name" in f or "cuisine" in f:
            if bot.emit:
                bot.emit({"type": "delta", "text": head + "\n"})
            broad = {k: v for k, v in f.items() if k not in ("dish_name", "cuisine")}
            alternatives = (await bot.tool("search_restaurants", **broad, **ordering))["matches"]
            names = list(dict.fromkeys(x["dish"]["name"].split(" (")[0] for x in alternatives))
            if names:
                bot.suggestions = ["Show alternatives", "New search"]
                choices = " or ".join(names[:2])
                return (f"{summary}\n{head}\nWould you like {choices} instead? "
                        "Type a dish name or ‘show alternatives’.")
        return (f"{summary}\n{head}\nWant to try a different search? "
                "Type ‘new search’ to reset price and time preferences while keeping dietary restrictions.")
    noun = "restaurant" if total == 1 else "restaurants"
    heading = f"I found {total} matching {noun} in {city}."
    if q.usual:
        heading = f"Your repeat dish is {target}. " + heading
    if rank == "eta":
        heading += " Fastest estimates first."
    if rank == "price":
        heading += " Lowest prices first."
    if total > 3:
        heading += f" Showing {offset + 1}–{offset + len(bot.options)} of {total}."
    bot.suggestions = menu.page_buttons(bot)
    lines = [summary, heading]
    for i, row in enumerate(bot.options, 1):
        d = row["dish"]
        lines.append(f"{i}. {bot.quantity} × {d['name']} from {row['restaurant_name']} "
                     f"— ₹{bot.quantity * d['price']}, {row['eta_minutes']} min")
    lines.append("Which option should I add? Choose by name or number." + (" Or ask for more." if total > offset + 3 else ""))
    return "\n".join(lines)
