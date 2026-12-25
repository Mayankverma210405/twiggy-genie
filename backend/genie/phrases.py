"""Small, composable English and romanized Hindi search expressions."""
import re

ACK = r"(?:ok(?:ay|ie+|k+)?|acha+|achha+|theek hai|got it|thanks)"
BROWSE = re.compile(
    r"(?:what (?:food|dishes|options)(?: do (?:you|we|u) have| are available)?"
    r"|what(?:'s| is) (?:on the menu|available)|(?:show|list)(?: me)? (?:the |all )?(?:menu|dishes|options)"
    r"|menu(?: dikhao)?|kya (?:kya )?(?:hai|milega)|kuch dikhao)"
)
ALLERGEN = r"(peanuts?|tree nuts?|dairy|eggs?|soy|gluten|shellfish)"
NUMBERS = {"ek": 1, "do": 2, "teen": 3, "chaar": 4, "paanch": 5}
PICKS = {"pehla": 1, "pehli": 1, "dusra": 2, "doosra": 2, "teesra": 3}


def edit_phrase(msg):
    # Only complete, unqualified commands. No acceptance or placement here.
    pick = re.fullmatch(r"(pehla|pehli|dusra|doosra|teesra) (?:wala|wali)(?: add karo)?", msg)
    if pick:
        return f"option {PICKS[pick[1]]}"
    qty = re.fullmatch(r"(?:isko |ise )?(ek|do|teen|chaar|paanch|[1-9]) kar (?:do|de)", msg)
    if qty:
        return f"make it {NUMBERS.get(qty[1], qty[1])}"


def exclusions(msg):
    msg = re.sub(r"\b(?:moongfali|mungfali|moongphali)\b", "peanut", msg)
    msg = re.sub(r"\bbina " + ALLERGEN + r"(?: ke)?\b", r"without \1", msg)
    return re.sub(r"\b" + ALLERGEN + r" (?:nahi|nhi)(?: chahiye)?\b", r"no \1", msg)


def search_phrase(msg):
    # This normalization is only used by the search router.
    msg = re.sub("^" + ACK + r"[, ]+", "", msg)
    msg = re.sub(r"^(?:bhai[, ]+)?(?:mujhe |mere liye )?", "", msg)
    msg = re.sub(r"\b(?:that (?:can be |is )?ready|that (?:arrives|comes)|delivered|ready|arriving) "
                 r"(?=(?:within|in|under) \d+\s*min)", "", msg)
    msg = re.sub(r"\b(\d+)\s*min(?:ute)?s? (?:mein|me)(?: aa jaye)?\b", r"in \1 min", msg)
    msg = re.sub(r"₹?(\d+) (?:rupees? |rs )?ke andar\b", r"under \1", msg)
    msg = re.sub(r"\b(?:kuch|anything)\b", "something", msg)
    msg = re.sub(r"\b(?:teekha|tikha|teekhi|tikhi)\b", "spicy", msg)
    msg = re.sub(r"\b(?:sasta|sasti)\b", "cheapest", msg)
    msg = re.sub(r"\b(?:meetha|mitha|mithai|sweets?)\b(?! (?:corn|potato|and sour))", "desserts", msg)
    return " ".join(msg.replace(",", " ").split())
