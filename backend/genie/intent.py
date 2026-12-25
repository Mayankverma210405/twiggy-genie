import re

from dataclasses import dataclass, field


# Supported quantity expressions
NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "ek": 1,
    "do": 2
}


COUNT = r"(\d{1,6}|" + "|".join(NUMBERS) + r")\b"


# Cuisine categories supported by the catalogue
CUISINES = (
    "south indian",
    "north indian",
    "street food",
    "healthy",
    "chinese",
    "seafood",
    "desserts"
)


# Structured representation of a customer request
@dataclass
class Intent:

    action: str

    quantity: int | None = None

    filters: dict = field(default_factory=dict)

    restaurant: str | None = None
    total_cap: int | None = None


# Convert numeric words into integers
def count(word):

    return int(word) if word.isdigit() else NUMBERS[word]


def parse(
    text,
    *,
    budget=None,
    has_target=False,
    has_preview=False
):

    # Normalize capitalization and whitespace
    s = " ".join(
        text.casefold().strip(" .!?").split()
    )

    # Confirmation requires an existing preview
    if s in {"yes", "confirm", "haan", "ha"}:

        return Intent(
            "confirm" if has_preview else "clarify"
        )

    # Customer declines
    if s in {"no", "no thanks", "nahi"}:
        return Intent("decline")

    # Cart inspection
    if s in {"show cart", "view cart", "my cart"}:
        return Intent("view_cart")

    # Checkout always begins with a preview
    if s in {"checkout", "preview order", "place order"}:
        return Intent("preview_order")

    # Context-dependent quantity changes
    edit = re.fullmatch(
        r"make (?:it|that) " + COUNT,
        s
    )

    if edit:

        n = count(edit[1])

        if n and has_target:
            return Intent("edit_quantity", n)

        return Intent("clarify")

    # Actions requiring conversation context
    if re.search(
        r"\b(?:swap|replace|remove|cancel|track)\b",
        s
    ):
        return Intent("follow_up")

    # Named restaurant lookup
    named = re.search(
        r"\bfrom ([^,]+)",
        s
    )

    if named:

        return Intent(
            "restaurant_lookup",
            restaurant=named[1].strip()
        )

    filters = {}

    cap = budget

    # Spoken limits must also survive a fallback to model extraction.
    # A stated budget is inclusive. "Under" retains its strict meaning.
    s = re.sub(r"\b(?:half (?:an? )?hour|aadhe ghante(?: mein| me)?)\b", "30 minutes", s)
    s = re.sub(r"\b(?:i have|i've got|we have|my budget is|budget(?: of| is)?) "
               r"(?:(?:₹|rs\.? *) *(\d+)\b|(\d+) (?:rupees?|rs)\b)",
               lambda m: "up to " + (m[1] or m[2]), s)
    s = re.sub(r"\b(under|below|up to|within|at most) (?:rs\.? *|₹ *)?(\d+) (?:rupees?|rs)\b",
               r"\1 \2", s)
    s = re.sub(r"\b(under|below|up to|within|at most) rs\.? *(\d+)\b", r"\1 \2", s)
    s = re.sub(r"(\d) and (?=(?:(?:in|within|under) )?\d+\s*min(?:ute)?s?\b)", r"\1 ", s)

    s = re.sub(r"\bfor (?:₹ *|rs\.? *)(\d+)\b", r"up to \1", s)
    # Extract the customer's spending limit
    price = re.search(
        r"\b(under|below|up to|within|at most)\s*₹?\s*(\d+)\b(?!\s*min)",
        s
    )

    if price:

        # Under 300 means strictly less than 300
        cap = int(price[2]) - int(
            price[1] in {"under", "below"}
        )

        if cap < 0:
            return Intent("clarify")

        s = s.replace(price[0], " ")

    # MCP filters restaurant ratings. Preserve strict "above" on float inputs.
    rating = re.search(r"\b(?:restaurants? )?rated (at least|above|over) ([0-5](?:\.\d{1,2})?)(?![\d.])(?: stars?)?\b", s)
    if rating:
        from math import nextafter, inf
        threshold = float(rating[2])
        if rating[1] != "at least":
            threshold = nextafter(threshold, inf)
        if threshold > 5:
            return Intent("clarify")
        filters["min_rating"] = threshold
        s = s.replace(rating[0], " ")

    # Extract the maximum delivery time
    eta = re.search(
        r"\b(?:(?:within|in|under) )?(\d+)\s*min(?:ute)?s?\b",
        s
    )

    if eta:

        filters["max_eta"] = int(eta[1])

        s = s.replace(eta[0], " ")

    # Remove common ordering expressions
    s = re.sub(
        r"\b(?:order|get me|i want|please|for the office)\b",
        " ",
        s
    ).strip()

    # Recognize quantities such as two dosas or biryani for two
    qty = (
        re.search(r"\bfor " + COUNT, s)
        or re.match(COUNT, s)
    )

    n = count(qty[1]) if qty else 1

    if n < 1:
        return Intent("clarify")

    if qty:

        s = (
            s[:qty.start()]
            + " "
            + s[qty.end():]
        )

    # Collect requested allergen exclusions
    exclusions = set()

    def avoid(match):

        name = (
            match[1] or match[2]
        ).replace(" ", "_")

        exclusions.add(
            name.removesuffix("s")
        )

        return " "

    allergen = (
        r"(peanuts?|tree nuts?|dairy|eggs?|soy|gluten|shellfish)"
    )

    s = re.sub(
        r"\b(?:(?:no|without|allergic to) "
        + allergen
        + r"|"
        + allergen
        + r"[ -]free)\b",
        avoid,
        s
    )

    if exclusions:

        filters["allergens"] = sorted(exclusions)

    # "I'm vegetarian" is a dietary statement, not a dish named "I'm".
    # Normalize only search text, after checking explicit approval commands.
    s = re.sub(r"\bi['’]m\b", "i am", s).strip(' .!?"“”')

    # Identify dietary preferences
    diets = [
        (r"jain", "jain"),
        (r"non[ -]?veg(?:etarian)?", "nonveg"),
        (r"eggetarian", "eggetarian"),
        (r"veg(?:etarian)?", "veg")
    ]

    for pattern, diet in diets:

        if re.search(
            r"\b" + pattern + r"\b",
            s
        ):

            filters["diet"] = diet

            s = re.sub(
                r"\b" + pattern + r"\b",
                " ",
                s
            )

            break

    # Recognize mild and spicy preferences
    if re.search(
        r"\b(?:not spicy|mild|less spicy)\b",
        s
    ):

        filters["max_spice"] = 2

        s = re.sub(
            r"\b(?:not spicy|mild|less spicy)\b",
            " ",
            s
        )

    elif re.search(r"\bspicy\b", s):

        filters["min_spice"] = 4

        s = re.sub(r"\bspicy\b", " ", s)

    # Normalize dessert requests
    s = re.sub(
        r"\bdessert\b",
        "desserts",
        s
    )

    # Extract cuisine
    for cuisine in CUISINES:

        if re.search(
            r"\b" + cuisine + r"\b",
            s
        ):

            filters["cuisine"] = cuisine.title()

            s = re.sub(
                r"\b" + cuisine + r"\b",
                " ",
                s
            )

            break

    # Initial interpretation of a light meal
    if "light" in s.split():

        filters.setdefault(
            "cuisine",
            "Healthy"
        )

    # Remove generic food-related expressions
    s = re.sub(
        r"\b(?:something|nice|food|light|lunch|dinner|breakfast|a|an|i am|that arrives)\b",
        " ",
        s
    )

    dish = " ".join(
        s.replace(",", " ").split()
    )

    # Normalize common plural dish names
    if dish:

        filters["dish_name"] = re.sub(
            r"\b(biryani|dosa|roll|salad|paratha|bowl)s\b",
            r"\1",
            dish
        )

    # Avoid acting on insufficient information
    if not filters and not price:

        return Intent("clarify")

    # Respect both the profile budget and requested limit
    if price and budget is not None:

        cap = min(budget, cap)

    # Convert total budget into a per-serving search limit
    if cap is not None:

        filters["max_price"] = cap // n

    return Intent(
        "search",
        n,
        filters,
        total_cap=cap
    )


def is_preference_search(intent):
    """A specific request can be expressed entirely through filters."""
    f = intent.filters
    return (
        intent.action == "search"
        and not f.get("dish_name")
        and not f.get("cuisine")
        and ("min_spice" in f or "max_spice" in f)
        and bool(f.get("diet") or f.get("allergens") or "max_eta" in f)
    )


def preference_summary(intent):
    if not is_preference_search(intent):
        return ""
    f = intent.filters
    labels = {"veg": "Vegetarian", "jain": "Jain", "eggetarian": "Eggetarian"}
    parts = []
    if f.get("diet") in labels:
        parts.append(labels[f["diet"]])
    if "min_spice" in f:
        parts.append(f"Spice {f['min_spice']}–5/5")
    if "max_spice" in f:
        parts.append(f"Spice up to {f['max_spice']}/5")
    if "max_price" in f:
        parts.append(f"Up to ₹{f['max_price'] * intent.quantity} total")
    if "max_eta" in f:
        parts.append(f"Estimated within {f['max_eta']} min")
    if f.get("allergens"):
        names = ", ".join(a.replace("_", " ") for a in f["allergens"])
        parts.append("Excluding dishes that list " + names)
    return " · ".join(parts)
