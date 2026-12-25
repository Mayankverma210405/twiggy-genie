"""Name resolution is local. A spelling correction can only initiate a search."""
import re

from backend.genie import selection


def plain(text):
    return " ".join(text.lower().replace("(", " ").replace(")", " ").split())


def variants(names):
    return {s for name in names if (s := name.partition(" (")[2].rstrip(")"))}


def canonical(text, sizes):
    words = plain(text).split()
    if len(words) > 1 and words[0] in sizes:
        words.append(words.pop(0))
    return " ".join(words)


def one_edit(a, b):
    """One insertion, deletion, replacement or adjacent transposition."""
    if len(a) > len(b):
        a, b = b, a
    if len(b) - len(a) > 1:
        return False
    k = next((i for i, c in enumerate(a) if c != b[i]), len(a))
    if len(a) < len(b):
        return a[k:] == b[k + 1:]
    return (a[k + 1:] == b[k + 1:] or
            (a[k:k+2] == b[k:k+2][::-1] and a[k+2:] == b[k+2:]))


def resolve(text, vocabulary):
    """Return the actual menu spelling, preserving an explicitly requested variant."""
    sizes = variants(vocabulary)
    phrase = canonical(text, sizes)
    names = {plain(name): name for name in vocabulary}
    if phrase in names:
        return names[phrase], False
    # Preserve partial dish searches like 'dosa'. Avoid guessing short names,
    # unfamiliar modifiers, ingredient exclusions, or competing corrections.
    base, _, suffix = phrase.rpartition(" ")
    if suffix not in sizes or not base:
        base, suffix = phrase, ""
    if not base or len(base) < 5 or not re.fullmatch(r"[a-z ]+", base):
        return None, False
    if any(f" {base} " in f" {name} " for name in names):
        return None, False
    matches = {name for name in vocabulary if "(" not in name
               and len(name.split()) == len(base.split()) and one_edit(base, name)}
    if len(matches) != 1:
        return None, False
    best = matches.pop()
    candidate = f"{best} ({suffix})" if suffix else best
    return (candidate, True) if candidate in vocabulary else (None, False)


# Write permission requires a complete, affirmative command and an exact,
# unique name in the current page. Bare names and questions only identify.
NAMED = re.compile(
    r"(?:(?:ok|okay|fine|please|alright|sure|then|also) ){0,3}"
    r"(?P<verb>(?:give me|add|i'll take|i will take|choose|select|go with|get me) )?"
    r"(?:the )?(?:(?P<qty>" + selection.NUMBER + r") (?:plates? of |servings? of )?)?"
    r"(?P<name>[a-z ()]+?)(?: to (?:my |the )?cart)?(?: please)?"
)


async def named_choice(bot, msg, raw):
    if not bot.options:
        return None
    match = NAMED.fullmatch(selection.normalize(msg))
    if not match:
        return None
    sizes = variants([row["dish"]["name"].lower() for row in bot.options])
    name = canonical(match["name"], sizes)
    hits = []
    for i, row in enumerate(bot.options, 1):
        label = row["dish"]["name"]
        if name in (plain(label), plain(label.partition(" (")[0])):
            hits.append((i, row))
    if not hits:
        return None
    if len(hits) > 1:
        bot.suggestions = [f"Option {i}" for i, _ in hits]
        return "Several choices match. " + " ".join(
            f"Option {i} is {row['dish']['name']} at {row['restaurant_name']} for ₹{row['dish']['price']} each."
            for i, row in hits) + " Which one did you mean?"
    i, row = hits[0]
    n = selection.number(match["qty"]) if match["qty"] else bot.quantity
    if not n:
        return "How many servings would you like?"
    if match["verb"] and "?" not in raw:
        return await bot.select(i, n)
    if n * row["dish"]["price"] > bot.option_limit:
        return selection.budget_reply(bot, i, n)
    bot.suggestions = [selection.label(i, n), "Show options"]
    return (f"Option {i} is {row['dish']['name']} at {row['restaurant_name']}. "
            f"{n} × ₹{row['dish']['price']} is ₹{n * row['dish']['price']}, "
            f"with an estimated {row['eta_minutes']} min delivery. Select it to review.")


COUNT = re.compile(
    r"(?:(?:do |are |is |why |can )?(?:you |we |i |there |these |those |that |it )?"
    r"(?:(?:only |just )?have |see |get |are there |are |is )?(?:only |just )?(?:three |3 |these |those |any more |more )?"
    r"(?:options|choices|restaurants|results)(?: for me| available| in total| here| all)?"
    r"|(?:is that|are these|is this) all(?: you have)?|how many(?: more)? (?:options|choices|restaurants|results)"
    r"(?: are there| do (?:i|we|you) have| in total| are available)?)"
)


def page_buttons(bot):
    buttons = []
    if bot.offset + len(bot.options) < bot.result_count:
        buttons.append("Show more")
    if bot.offset:
        buttons.append("Previous page")
    return buttons


def explain_page(bot):
    total = bot.result_count
    start, end = bot.offset + 1, bot.offset + len(bot.options)
    noun = "restaurant matches" if total == 1 else "restaurants match"
    bot.suggestions = page_buttons(bot) + ["Show options"]
    more = total - end
    if more:
        count = "There’s 1 more" if more == 1 else f"There are {more} more"
        hint = f"{count}. Say ‘show more’ or choose by name."
    else:
        hint = "That’s the last page. You can choose by name or change the search."
    visible = str(start) if start == end else f"{start}–{end}"
    return f"{total} {noun} your filters. I’m showing {visible}, one dish per restaurant. {hint}"
