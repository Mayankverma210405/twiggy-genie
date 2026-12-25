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
    msg = re.sub(r"\b" + ALLERGEN + r" (?:nahi|nhi)(?: chahiye)?\b", r"no \1", msg)
    msg = re.sub(r"\b(?:groundnuts?)\b", "peanut", msg)
    msg = re.sub(r"\btree[-_]nuts?\b", "tree nuts", msg)
    msg = re.sub(r"\b(?:avoid|exclude|allergy to|allergies to|intolerant to)\b", "without", msg)
    msg = re.sub(r"\b(?:i have (?:an? )?)?" + ALLERGEN + r" (?:allergy|intolerance)\b", r"without \1", msg)
    msg = re.sub(r"\b(?:i am|i['’]m) allergic to\b", "without", msg)
    # Expand the list before punctuation is stripped. Every member must be a
    # separate restriction, including after the first comma or conjunction.
    join = r"(?:\s*,\s*(?:(?:and|or) )?|\s+(?:and|or|aur|ya)\s+|\s*[/&+]\s*)"
    group = r"\b(?:no|without|allergic to) " + ALLERGEN + r"\b(?:" + join + ALLERGEN + r"\b)+"
    return re.sub(group, lambda m: " ".join("without " + a for a in re.findall(
        r"\b" + ALLERGEN + r"\b", m[0])), msg)


def mentioned_allergens(msg):
    names = re.findall(r"\b(?:no|without|allergic to) " + ALLERGEN + r"\b", msg)
    names.extend(re.findall(r"\b" + ALLERGEN + r"[ -]free\b", msg))
    return {a.removesuffix("s").replace(" ", "_") for a in names}


def search_phrase(msg):
    # Retain decimal points and every restriction across sentence boundaries.
    msg = re.sub(r"(?<!\brs)\.(?=\s)", " ", msg)
    msg = re.sub(r"\bdikhao\b", " ", msg) if not BROWSE.fullmatch(msg) else msg
    msg = " ".join(msg.split())
    # This normalization is only used by the search router.
    msg = msg.replace("’", "'")
    msg = re.sub("^" + ACK + r"[, ]+", "", msg)
    msg = re.sub(r"^(?:bhai[, ]+)?(?:mujhe |mere liye )?", "", msg)
    msg = re.sub(r"^(?:(?:fine|ok|okay|sure|also|hello|hi|hey|alright|please)[, ]+)+", "", msg)
    msg = re.sub(r"^(?:i )?(?:also )?want to (?:see|browse|look at|check out|view|order) ", "", msg)
    msg = re.sub(r"^want ", "", msg)
    # Polite framing is disposable only on the read-only search route.
    msg = re.sub(r"^(?:(?:please|hey|genie|well|um|uh|actually)[, ]+)+", "", msg)
    msg = re.sub(r"^(?:i(?:'d| would)? (?:really )?(?:like|love)|i'm (?:craving|looking for|in the mood for)"
                 r"|i feel like|like|can (?:i|we) (?:have|get|see)|could (?:i|we) (?:have|get|see)"
                 r"|(?:can |could )?you (?:show|give|find) me|give me|how about|what about) ", "", msg)
    msg = re.sub(r"^(?:can|could|may) (?:i|we) (?:not )?(?:know|see|ask) ", "", msg)
    msg = re.sub(r"^what (?:all )?(?:things|items|meals|choices|dishes|food|options) (?:are |is )?"
                 r"(?:available|on offer)(?: in)?$", "show menu", msg)
    msg = re.sub(r"^what (?:dishes|meals|food|options) (?:can|could) (?:we|i) (?:get|order|try|have)$",
                 "show menu", msg)
    # Normalize the browse instruction, leaving every price, time and
    # dietary modifier for the same constraint parser used on named dishes.
    menu = re.fullmatch(
        r"(?:(?:show|list|display|see|browse|view|find)(?: me)? )?(?:the |your |all |our )?"
        r"(?:me+nu|menu|list|options|choices|dishes|items)"
        r"(?: (?:of|for|with) (?:food |the )?(?:options|choices|items|dishes))?"
        r"(?: (?:for )?(.+))?", msg)
    if menu:
        msg = "show menu" if not menu[1] or menu[1] in {"please", "dikhao"} else "something " + menu[1]
    msg = re.sub(r"\blight (?:meal|food|snack)\b", "light", msg)
    msg = re.sub(r"^(?:what's|what is) (?:available|on (?:the )?menu)(?: in)?$", "show menu", msg)
    msg = re.sub(r"\b(?:something|anything) (?:a little |really |very )?(?:with (?:a bit of )?spice|hot and spicy)\b",
                 "something spicy", msg)
    msg = re.sub(r"\b(?:really|very|a little) (?=spicy\b)", "", msg)
    msg = re.sub(r"\b(?:that (?:can be |is )?ready|that (?:arrives|comes)|delivered|ready|arriving) "
                 r"(?=(?:within|in|under) \d+\s*min)", "", msg)
    msg = re.sub(r"\b(\d+)\s*min(?:ute)?s? (?:mein|me)(?: aa jaye)?\b", r"in \1 min", msg)
    msg = re.sub(r"₹?(\d+) (?:rupees? |rs )?ke andar\b", r"under \1", msg)
    msg = re.sub(r"\b(?:kuch|anything)\b", "something", msg)
    msg = re.sub(r"\b(?:teekha|tikha|teekhi|tikhi)\b", "spicy", msg)
    msg = re.sub(r"\b(?:sasta|sasti)\b", "cheapest", msg)
    msg = re.sub(r"\b(?:meetha|mitha|mithai|sweets?)\b(?! (?:corn|potato|and sour))", "desserts", msg)
    return " ".join(msg.replace(",", " ").split())
