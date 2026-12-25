"""Resolve references to the current suggestions. No model or database writes here."""
import re
from dataclasses import dataclass

from backend.genie.intent import NUMBERS

WORDS = {**NUMBERS, "teen": 3, "chaar": 4, "paanch": 5}
NUMBER = r"(?:[0-9]{1,6}|" + "|".join(WORDS) + r")"
PICK = r"(?:option|choice|number)\s*(?:number )?#?(?P<pick>[1-9]|one|two|three|ek|do|teen)"
UNIT = r"(?:servings?|portions?|plates?)"
PORTIONS = rf"(?P<qty>{NUMBER}) {UNIT}"
PREFIX = r"(?:(?:please|add|choose|select|give me|i want|i'll take|go with|i would like|i'd like) ){0,3}"
# An unqualified pair such as "option 1 and 2" can mean two choices.
# A serving unit or an explicit quantity connector removes that ambiguity.
REQUEST = re.compile(
    PREFIX + PICK + rf"(?: (?:(?:with|for|x) (?P<n>{NUMBER})(?: {UNIT})?|(?:and )?{PORTIONS}))?(?: please)?"
)
REVERSE = re.compile(PREFIX + PORTIONS + r" (?:of |for |from )?" + PICK + r"(?: please)?")
NEGATED = re.compile(r"\b(?:don'?t|do not|not|never|no|skip|avoid|except|cancel|nahi|mat)\b")
MENTION = re.compile(r"\b(?:option|choice|number)\s*(?:number )?#?(?:\d+|one|two|three|to|too)\b")
QUESTION = re.compile(r"^(?:how much|what|which|is|are|does|do you|tell me|compare|can you tell)\b")


@dataclass(frozen=True)
class Pick:
    index: int
    quantity: int | None = None


def number(token):
    return int(token) if token.isdigit() else WORDS[token]


def normalize(msg):
    return " ".join(msg.replace("’", "'").replace(",", " ").split())


def explicit_pick(msg):
    match = REQUEST.fullmatch(msg) or REVERSE.fullmatch(msg)
    if match:
        fields = match.groupdict()
        qty = fields.get("qty") or fields.get("n")
        return Pick(number(match["pick"]), number(qty) if qty else None)
    ordinal = re.fullmatch(PREFIX + r"(?:the )?(first|second|third)(?: one| option)?(?: please)?", msg)
    if ordinal:
        return Pick(("first", "second", "third").index(ordinal[1]) + 1)


def label(i, n):
    return f"Option {i}, {n} " + ("serving" if n == 1 else "servings")


def ask_option(bot):
    bot.question = "option_number"
    bot.suggestions = [f"Option {i}" for i in range(1, len(bot.options) + 1)]
    rows = [f"{i} · {row['dish']['name']} at {row['restaurant_name']} — ₹{row['dish']['price']} each"
            for i, row in enumerate(bot.options, 1)]
    units = "serving" if bot.quantity == 1 else "servings"
    return "\n".join(rows + [f"Which option number would you like for {bot.quantity} {units}?"])


def budget_reply(bot, i, n):
    price = bot.options[i - 1]["dish"]["price"]
    total = price * n
    cap = bot.option_limit
    lines = [f"Option {i} costs ₹{total} for {n} × ₹{price}. That’s ₹{total - cap} over your ₹{cap} limit.",
             "Your cart is unchanged."]
    alternatives = [(j, n) for j, row in enumerate(bot.options, 1)
                    if row["dish"]["price"] * n <= cap]
    if cap >= price:
        alternatives.append((i, cap // price))
    for j, qty in alternatives:
        row = bot.options[j-1]
        bot.suggestions.append(label(j, qty))
        lines.append(f"{label(j, qty)} at {row['restaurant_name']} — ₹{qty * row['dish']['price']}")
    if not alternatives:
        bot.suggestions = ["New search"]
        return "\n".join(lines + ["What would you like to try instead?"])
    return "\n".join(lines + ["Which combination would you like?"])


def ambiguous_pick(bot, msg):
    # Homophones and extraneous words can suggest a reading but never authorize it.
    if NEGATED.search(msg):
        return "I skipped that selection. Your cart is unchanged. Which option and quantity would you like instead?"
    hints = list(MENTION.finditer(msg))
    portions = list(re.finditer(r"\b" + PORTIONS + r"\b", msg))
    if len(hints) == len(portions) == 1 and not re.search(r"\b(?:or|and|maybe|either)\b", msg):
        guess = explicit_pick(re.sub(r"\b(?:to|too)\b", "two", hints[0][0]))
        qty = number(portions[0]["qty"])
        if guess and 1 <= guess.index <= len(bot.options) and qty:
            i = guess.index
            if qty * bot.options[i-1]["dish"]["price"] > bot.option_limit:
                return "I may have misheard. " + budget_reply(bot, i, qty)
            bot.suggestions = [label(i, qty)]
            return f"Did you mean {label(i, qty)}? Select it to review. Your cart is unchanged."
    return "Which option and quantity did you mean? For example, ‘option 1, two servings’. Your cart is unchanged."


def compare(bot, metric):
    """Answer a question about current choices without selecting anything."""
    def key(row):
        return row["eta_minutes"] if metric == "fastest" else row["dish"]["price"]
    best = min(key(row) for row in bot.options)
    lines = []
    for i, row in enumerate(bot.options, 1):
        if key(row) != best:
            continue
        total = row["dish"]["price"] * bot.quantity
        lines.append(f"Option {i} is {metric}. {row['dish']['name']} at {row['restaurant_name']} "
                     f"— ₹{total} for {bot.quantity}, {row['eta_minutes']} min.")
        if total <= bot.option_limit:
            bot.suggestions.append(f"Option {i}")
    return "\n".join(lines + ["Which option would you like?" if bot.suggestions else
                               "That exceeds your budget. How many servings would you like?"])
