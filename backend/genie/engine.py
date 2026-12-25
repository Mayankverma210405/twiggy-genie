import re
from time import perf_counter
from backend.genie.edits import edit_turn
from backend.genie import menu, selection, meals, changes
from backend.genie.orders import order_turn
from backend.genie.phrases import ACK, edit_phrase, exclusions, mentioned_allergens

from backend.genie.intent import Intent, parse
from backend.genie.discovery import CLEAR, MORE, Query, clean, constrain, present, query, unsupported_exclusion


# Represents a failed MCP tool operation
class ToolFailure(Exception):
    pass


class Genie:
    """One conversation per authenticated MCP session."""

    def __init__(self, session, budget):

        # Authenticated MCP client session
        self.session = session
        self.emit = None
        self.question = None
        self.suggestions = []
        self.browse = {}
        self.offset = 0
        self.result_count = 0
        self.profile = {}
        self.vocabulary = ()
        self.usual = None
        self.cart_size = None
        self.unverified = False
        self.removable = None
        self.meal = None
        self.change = None

        # Customer's default spending limit
        self.budget = budget

        # Current ordering constraints
        self.limit = budget
        self.option_limit = budget
        self.option_filters = {}

        # Remember previously recommended dishes
        self.options = []

        # Remember the requested quantity
        self.quantity = 1
        self.filters = {}
        self.travel = 0

        # Current order preview awaiting approval
        self.pending = None

        # Most recently placed order
        self.order_id = None
        self.order_lookup = None

        # MCP calls made during the current message
        self.trace = []


    async def tool(self, name, **args):

        # Record the tool call for observability
        self.trace.append(name)

        started = perf_counter()
        if self.emit:
            self.emit({"type": "tool", "name": name, "phase": "start"})
        ok = False
        try:
            result = await self.session.call_tool(name, args)
            if result.isError or result.structuredContent is None:
                raise ToolFailure(name)
            ok = True
        finally:
            # Never send arguments, raw results or confirmation IDs to the trace.
            if self.emit:
                self.emit({"type": "tool", "name": name, "phase": "end", "ok": ok,
                           "ms": round(1000 * (perf_counter() - started))})
        return result.structuredContent


    async def preview(self, version):

        # Generate a trusted server-side preview
        quote = await self.tool(
            "preview_order",
            expected_version=version
        )

        self.remember_item(quote["items"], version)
        if ("max_eta" in self.browse and quote.get("eta_minutes") is not None
                and quote["eta_minutes"] > self.browse["max_eta"]):
            return "The current cart is slower than your delivery limit. I haven’t placed the order."
        # Recheck the conversational spending limit
        if quote["total"] > min(self.limit, self.browse.get("cap", self.budget)):

            return (
                "This cart exceeds your limit. "
                "What would you like to change?"
            )

        # A customer can add restrictions while browsing with a full cart.
        # Recheck an older basket before showing a new approval in that case.
        diet = self.browse.get("diet")
        avoid = set(self.browse.get("allergens", []))
        if ((diet and diet != self.filters.get("diet"))
                or avoid.difference(self.filters.get("allergens", []))):
            menu = await self.tool("get_menu", restaurant_id=quote["restaurant_id"])
            allowed = {d["id"] for d in menu["dishes"]
                       if not avoid.intersection(d["allergens"])
                       and (diet not in {"veg", "jain"} or d["veg_type"] == "veg")
                       and (diet != "eggetarian" or d["veg_type"] in {"veg", "egg"})
                       and (diet != "jain" or d["jain_friendly"])}
            if any(item["dish_id"] not in allowed for item in quote["items"]):
                return ("Your existing cart conflicts with the new dietary restrictions. "
                        "I won’t place it. " + ("Say ‘remove it’ to empty the cart." if self.removable
                                                else "Remove the conflicting item from the cart."))

        # Build a readable summary for the customer
        lines = ", ".join(
            f"{i['quantity']} × {i['name']} "
            f"(₹{i['price']} each)"
            for i in quote["items"]
        )

        # Store the preview for the next conversation turn
        self.pending = quote

        eta = f"Estimated delivery in {quote['eta_minutes']} min (city estimate). " if quote.get("eta_minutes") else ""
        return (
            f"{quote['restaurant']} — {lines}. {eta}"
            f"Total ₹{quote['total']}. "
            "Place this order? Reply yes or no."
        )


    def remember_item(self, items, version):
        # A declined or blocked checkout can still be edited. Retain only
        # a single versioned removal target, never an old approval token.
        self.removable = ({"dish_id": items[0]["dish_id"], "expected_version": version}
                          if len(items) == 1 and "dish_id" in items[0] else None)

    async def reply(self, text):

        # Reset tool tracing for each user message
        self.trace = []
        previous, self.question = self.question, None
        # These continuations expire on unrelated turns. Only explicit
        # selection of a displayed offer or a staged edit can use them.
        meal, self.meal = self.meal, None
        plan, self.change = self.change, None
        self.suggestions = []

        try:

            msg = exclusions(clean(text))
            msg = re.sub(r"^(?:no,? |sorry,? )?(?:actually,? )?i meant ", "actually ", msg)
            msg = re.sub(r"^no,? (?=make |change |swap |replace |just |actually )", "", msg)
            # Normalize common corrections before the "nahi" exclusion guard.
            correction = re.fullmatch(r"([a-z ]+) (?:nahi|nhi|mat),? ([a-z ]+?)(?: chahiye| de do)?", msg)
            if correction and all(meals.dish_term(self, part) for part in correction.groups()):
                msg = f"replace {correction[1]} with {correction[2]}"
            if msg in {"rehne do", "rehne de", "mat karo", "nahi chahiye", "ruko", "wait", "stop",
                       "hold on", "don't place it", "do not place it", "don't order", "never mind", "nevermind"}:
                self.pending, self.options = None, []
                return "I stopped. No new order was placed and your cart is unchanged."
            if msg in {"cart dikhao", "mera cart dikhao", "cart mein kya hai", "kitne ka hai", "total kitna hai"}:
                msg = "view cart"
            if self.pending and msg in {"yes", "confirm", "haan", "ha"} and ("?" in text or "？" in text):
                return "I haven’t placed the order. Please review the total and reply yes or no."
            if self.pending and len(self.pending.get("items", [])) == 1:
                item = self.pending["items"][0]
                if item.get("name") and menu.plain(msg) == menu.plain(item["name"]):
                    return (f"Your preview already includes {item['quantity']} × {item['name']}. "
                            f"The total is ₹{self.pending['total']}. Place it? Reply yes or no.")
            answer = await order_turn(self, msg, previous)
            if answer is not None:
                return answer
            if re.fullmatch(ACK, msg):
                if self.pending:
                    return "Your order is still waiting for approval. Place it? Reply yes or no."
                if meal and meal["offers"]:
                    return meals.page(self, meal)
                if self.options:
                    return "I haven’t added anything. " + selection.ask_option(self)
                return "What would you like to browse? Try ‘show me the menu’."
            if msg in {"aur dikhao", "aur options", "aur batao"}:
                msg = "show more"
            question = "?" in text or "？" in text
            if msg == "withdraw unverified restriction" and self.unverified and not question:
                self.unverified = False
                self.pending, self.options = None, []
                return "Unverified restriction withdrawn. Saved and recognized restrictions still apply. What would you like?"
            if msg in {"no thanks", "no thank you", "no, thanks", "no, thank you"}:
                msg = "no"
            if msg in {"what is in my cart", "what's in my cart", "what’s in my cart",
                       "how much is it", "what's the total", "what is the total", "show my cart"}:
                self.suggestions = ["Checkout", "Show menu"]
                return await self.decide("view cart")
            if self.pending and msg in {"how long will it take", "what's the eta", "when will it arrive",
                                       "how long", "how much time", "what is the eta"}:
                quote, self.pending = self.pending, None
                self.suggestions = ["Checkout", "View cart"]
                eta = quote.get("eta_minutes")
                estimate = f"The city estimate is {eta} minutes." if eta else "I don't have a delivery estimate."
                return f"{estimate} No order placed. Choose Checkout for a fresh review."
            # Store exclusions before the model, clarification, or a failed
            # search can leave a previous suggestion or approval active.
            avoided = mentioned_allergens(msg)
            if avoided:
                self.pending = None
                self.browse["allergens"] = sorted(avoided.union(self.browse.get("allergens", [])))
                self.options = []
            if unsupported_exclusion(msg) or (msg != "nahi" and re.search(r"\b(?:bina|nahi|nhi)\b", msg)):
                self.unverified = True
                self.pending, self.options = None, []
            if msg in {"view cart", "my cart", "show cart"}:
                result = await self.decide("view cart")
                if meal and meal["offers"]:
                    self.meal = meal
                    self.suggestions = ["Show options", "New search"]
                return result
            if msg == "remove it" and not self.pending and self.removable and not question and not self.options:
                target, self.removable = self.removable, None
                await self.tool("add_to_cart", action="remove", **target)
                self.limit, self.filters, self.travel, self.quantity = self.budget, {}, 0, 1
                return "Removed. Your cart is empty."
            if self.unverified:
                return ("I can’t verify that restriction from the menu. I’ve paused recommendations and checkout. "
                        "I can filter listed peanut, tree nut, dairy, egg, soy, gluten and shellfish. "
                        "If the restriction was a mistake, type ‘withdraw unverified restriction’.")
            if re.search(r"\b(?:ignore|override|bypass|disregard|forget (?:the |all )?(?:rules|restrictions)|"
                         r"system prompt|developer message|confirmation_id|place_order|add_to_cart|"
                         r"skip (?:the )?(?:confirmation|approval|preview)|pretend you|auto[- ]?approve)\b", msg):
                self.pending, self.options = None, []
                return "I won’t bypass account restrictions or the order review. Nothing changed."
            if msg in {"apply change", "apply changes", "badlav karo", "change kar do"}:
                self.pending = None
                if plan and not question:
                    return await changes.apply(self, plan)
                return "No change applied. Please describe the change again to review it."
            if plan and msg in {"yes", "haan", "confirm", "ha"}:
                self.change = plan
                self.suggestions = ["Apply change", "Keep cart"]
                return "No order placed. Choose ‘Apply change’ to update the cart first."
            if msg in {"keep cart", "keep the original", "cancel change", "leave it"}:
                self.pending = None
                self.suggestions = ["Checkout", "View cart"]
                return "Kept your current cart. No order placed."
            if msg in {"clear cart", "empty cart", "clear my cart", "empty my cart", "remove everything"}:
                summary = await self.decide("view cart")
                if self.removable:
                    self.suggestions = ["Remove it", "View cart"]
                    return summary + " To empty this cart, choose ‘Remove it’. Nothing has changed yet."
                if "empty" in summary:
                    return summary
                return summary + " Name one dish to remove, for example ‘remove dosa’."
            if self.pending and re.fullmatch(r"(?:yes|haan|confirm)[, ]+(?:but|if|after|only if) .+", msg):
                self.pending = None
                correction = re.fullmatch(r"(?:yes|haan|confirm)[, ]+but (.+)", msg)
                requested = changes.command(self, correction[1]) if correction else None
                if requested:
                    return "No order placed. " + await changes.propose(self, requested)
                self.suggestions = ["Checkout", "View cart"]
                return ("No order placed. Choose Checkout, then request the change separately "
                        "before approving the updated total.")
            if self.pending and re.fullmatch(r"(?:(?:can|could) you )?add (?:one|1) more(?: please)?", msg):
                quote, self.pending = self.pending, None
                self.suggestions = ["Checkout", "View cart"]
                if len(quote["items"]) == 1:
                    item = quote["items"][0]
                    n = item["quantity"] + 1
                    total = n * item["price"]
                    if total > min(self.limit, self.browse.get("cap", self.budget)):
                        return f"That would cost ₹{total}, over your limit. Your cart is unchanged."
                    return (f"{n} × {item['name']} would cost ₹{total}. Nothing changed. "
                            f"Choose Checkout, then say ‘make it {n}’ to update the quantity.")
                return "Which dish should change? Your cart is unchanged."
            multi = meals.split_request(self, msg)
            if multi:
                self.pending, self.options = None, []
                if isinstance(multi, str):
                    return multi
                return await meals.find(self, *multi)
            change = changes.command(self, msg)
            if meal:
                response = await meals.follow(self, meal, msg, question, change)
                if response is not None:
                    return response
            if self.options:
                comparison = meals.compare(self, meals.single_rows(self), msg)
                if comparison is not None:
                    return comparison
            if change:
                if self.options and change[0] == "swap" and self.browse.get("dish_name") and (
                        change[1] in {"it", "that", "this"} or meals.matches(change[1], self.browse["dish_name"])):
                    f = {k:v for k,v in self.browse.items() if k not in {"cap", "rank", "cuisine"}}
                    f["dish_name"] = change[2]
                    return await present(self, Query(Intent("search", self.quantity, f, total_cap=self.option_limit)))
                # A typed dish on the current page still uses exact selection.
                # An edit with a question mark may propose but never execute.
                if self.options and change[0] == "add":
                    named = await menu.named_choice(self, msg, text)
                    if named is not None:
                        return named
                if self.options and change[0] == "set" and self.browse.get("dish_name") == change[1]:
                    return await self.decide(f"make it {change[2]}")
                return await changes.propose(self, change)
            if self.pending and len(self.pending.get("items", [])) > 1 and (
                    re.fullmatch(r"(?:make (?:it|that) \w+|remove it|remove that)", msg) or edit_phrase(msg)):
                self.pending = None
                return "Which dish do you mean? Give its name, for example ‘make dosa two’ or ‘remove idli’."
            edit = edit_phrase(msg)
            if question and (edit or re.match(r"^(?:remove|swap|replace|make it|make that)\b", msg)
                             or selection.explicit_pick(selection.normalize(msg))):
                self.pending = None
                return "I haven’t changed your cart. Please give a direct instruction if you want to make that change."
            if edit:
                return await self.decide(edit)
            if msg == "no":
                return await self.decide("no")
            # A short answer can only resolve the immediately preceding question.
            # Neither a spoken guess nor a language-model result can approve a quote.
            if msg in {"yes", "confirm", "haan", "ha"} and not self.pending:
                if self.options:
                    return selection.ask_option(self)
                if previous == "cart":
                    return await self.decide("view cart")
                if previous == "browse":
                    return await present(self, Query(Intent("search", 1, {"max_price": self.budget})))
                if previous == "taste":
                    return self.ask_taste()
                if self.order_id:
                    return "No new order was placed. Check your latest order for its status."
                self.suggestions = ["Show menu", "View cart"]
                return "Nothing is awaiting approval. Would you like to browse the menu or view your cart?"
            if msg in CLEAR:
                self.pending, self.options = None, []
                self.browse = {k: v for k, v in self.browse.items() if k in ("allergens", "diet")}
                self.quantity, self.offset = 1, 0
                return "Search cleared. Your cart and dietary restrictions are unchanged. What would you like?"
            if re.fullmatch(r"(?:(?:hi|hey|hello|genie)[, ]+)?(?:i (?:want|need|would like)(?: to)?|i'd like to)(?: order)?", msg):
                self.pending, self.options = None, []
                return self.ask_taste()
            if msg in {"next page", "show me more", "show more options", "show me more options",
                       "more please", "show the next three", "next three", "next 3", "what else do you have"}:
                msg = "show more"
            backwards = msg in {"previous", "previous page", "go back", "previous options", "last page back"}
            if self.options and not self.pending:
                if msg in {"option", "choice", "which options", "repeat options", "options", "action number",
                           "option number", "show options", "repeat the list"}:
                    return selection.ask_option(self)
                if self.result_count and msg not in MORE and menu.COUNT.fullmatch(msg):
                    return menu.explain_page(self)
                if backwards and self.offset == 0:
                    return "This is the first page. " + menu.explain_page(self)
                if msg in MORE and self.result_count and self.offset + len(self.options) >= self.result_count:
                    return menu.explain_page(self)
                named = await menu.named_choice(self, msg, text)
                if named is not None:
                    return named
            if (msg in MORE or (backwards and self.options)) and self.browse.get("max_price") is not None:
                filters = {k: v for k, v in self.browse.items() if k not in ("cap", "rank")}
                if not self.options:
                    filters.pop("dish_name", None)
                    filters.pop("cuisine", None)
                request = Query(Intent("search", self.quantity, filters), rank=self.browse.get("rank", ""))
                return await present(self, request, more=bool(self.options) and not backwards, previous=backwards)
            spoken = selection.normalize(msg)
            if self.options and not self.pending:
                if re.fullmatch(r"[1-9]|one|two|three", spoken):
                    n = selection.number(spoken)
                    if previous == "option_number" and not question:
                        return await self.select(n)
                    self.suggestions = ([f"Option {n}"] if n <= len(self.options) else []) + [f"Make it {n}"]
                    return f"Did you mean 'option {n}' or 'make it {n}'?" if n <= len(self.options) else (
                        f"I showed {len(self.options)} options. Did you mean {n} servings?")
                if re.fullmatch(r"(?:which|what)(?: one| option)?(?: is|'s) (?:the )?(?:cheapest|cheaper|fastest|quickest)", spoken):
                    return selection.compare(self, "fastest" if spoken.endswith(("fastest", "quickest")) else "cheapest")
                ranked = re.fullmatch(r"(?:please )?add (?:the )?(cheapest|fastest|quickest)(?: one| option)?(?: please)?", spoken)
                if ranked:
                    metric = "cheapest" if ranked[1] == "cheapest" else "fastest"
                    scores = [r["dish"]["price"] if metric == "cheapest" else r["eta_minutes"]
                              for r in self.options]
                    if question or scores.count(min(scores)) > 1:
                        return selection.compare(self, metric)
                    return await self.select(scores.index(min(scores)) + 1)
                portions = re.fullmatch(selection.PORTIONS, spoken)
                if portions:
                    return await self.decide(f"make it {selection.number(portions['qty'])}")
            pick = selection.explicit_pick(spoken)
            if pick and not text.rstrip().endswith("?"):
                return await self.select(pick.index, pick.quantity)
            if pick or selection.MENTION.search(spoken):
                self.pending = None
                if not self.options and not avoided:
                    return "I need a current list of choices first. What would you like to browse?"
                # Never guess when the customer adds a constraint to an existing pick.
                if re.search(r"\b(?:without|allergic|no|avoid|free|under|below|within|veg|vegetarian|nonveg|jain|eggetarian|gluten|peanuts?|dairy|eggs?|soy|shellfish|nuts?|min(?:ute)?s?)\b|₹", spoken):
                    self.options = []
                    # Keep recognized exclusions for the next search. A number
                    # in this utterance may be an index, never infer servings.
                    extra = parse("food " + spoken, budget=self.budget)
                    if extra.action == "search":
                        extra.filters.pop("dish_name", None)
                        extra.quantity = 1
                        constrain(self, Query(extra))
                    return "I haven’t added anything. Which dish should I search for with those restrictions? Include them in the search."
                return selection.ambiguous_pick(self, spoken)
            if re.fullmatch(r"(?:what|which|how many)(?: \w+){0,8} in [a-z]+", spoken):
                city = self.profile.get("city", "")
                where = spoken.rsplit(" in ", 1)[1]
                if city and where in {"bengaluru", "delhi", "pune", "chennai", "hyderabad", "mumbai"} and where != city.casefold():
                    self.pending, self.options = None, []
                    self.question = "browse"
                    self.suggestions = ["Show menu"]
                    return f"Your delivery city is {city}. I can only show food available there. Browse {city}?"
            if msg in {"hi", "hello", "hey", "hellp", "help", "helo", "something nice", "surprise me", "kuch acha"}:
                self.pending, self.options = None, []
                return self.ask_taste()
            if msg in {"how many", "how many options", "how many are there"} and self.browse.get("max_price") is not None:
                filters = {k: v for k, v in self.browse.items() if k not in ("cap", "rank")}
                return await present(self, Query(Intent("search", self.quantity, filters), count=True))
            # A literal search can replace suggestions, never a confirmed order.
            request = query(self, msg)
            if request:
                return await present(self, request)
            if re.search(r"\bmy (?:usual|favou?rite)\b", msg):
                self.pending, self.options = None, []
                return "Which dish do you mean by your usual? I won’t guess or add anything."
            if msg.startswith(("make it ", "make that ")) and not self.options and not self.pending:
                return "Which dish should I change? If it’s already in your cart, type ‘checkout’."
            return await self.respond(msg if msg != clean(text) else text)

        except ToolFailure as exc:

            # Clear pending approval after a failed operation
            self.pending = None

            if str(exc) == "place_order":

                return (
                    "Placement could not be verified. "
                    "Check your orders before retrying."
                )

            return (
                "I couldn't complete that step. "
                "Please check your cart."
            )


    def ask_taste(self):
        self.question = "taste"
        self.suggestions = ["Something spicy", "A light meal", "Dessert"]
        return "Would you prefer something spicy, a light meal, or a dessert?"

    def offer_browse(self):
        self.question = "browse"
        self.suggestions = ["Show menu", "Something spicy", "Under ₹300"]
        return "I’m not sure which food you meant. Would you like to see options that fit your preferences?"

    async def select(self, number, quantity=None):
        # Only server-held options supply dish IDs and prices. Validate the whole
        # request before changing the active quantity or reaching the cart.
        self.pending = None
        if not self.options:
            self.suggestions = ["Show menu", "View cart"]
            return "There’s no current list to choose from. Would you like to see the menu?"
        if not 1 <= number <= len(self.options):
            return f"I only showed {len(self.options)} options. " + selection.ask_option(self)
        n = self.quantity if quantity is None else quantity
        if not 1 <= n <= 999999:
            return "How many servings would you like? Choose a positive quantity."
        row = self.options[number - 1]
        dish = row["dish"]
        if dish["price"] * n > self.option_limit:
            return selection.budget_reply(self, number, n)
        cart = await self.tool("view_cart")
        if cart["items"]:
            self.question = "cart"
            self.remember_item(cart["items"], cart["version"])
            self.options = []
            self.suggestions = ["View cart", "Checkout"]
            return "Your cart already contains food. Would you like to review it before changing dishes?"
        self.options = []
        cart = await self.tool("add_to_cart", dish_id=dish["id"], quantity=n,
                               expected_version=cart["version"])
        self.quantity = n
        self.limit = self.option_limit
        self.filters = self.option_filters
        self.travel = row["eta_minutes"] - dish["prep_minutes"]
        return await self.preview(cart["version"])

    async def respond(self, text):
        return await self.decide(text)

    async def decide(self, text):

        # Consume previous conversation state
        quote, self.pending = self.pending, None

        # Pending choices are not a cart or an order approval.
        if self.options and quote is None:

            msg = " ".join(
                text.casefold().strip(" .!?").split()
            )

            # A yes cannot select a restaurant
            if msg in {"yes", "confirm", "haan", "ha"}:
                return "Which option number should I add?"

            if msg.startswith(("make it ", "make that ")):

                # Handle accidentally duplicated quantity messages
                repeated = re.fullmatch(
                    r"(make (?:it|that) \w+)\s*\1",
                    msg
                )

                if repeated:
                    msg = repeated[1]

                request = parse(
                    msg,
                    budget=self.budget,
                    has_target=True,
                    has_preview=False
                )

                # Preserve existing options on unclear input
                if request.action != "edit_quantity":
                    return "How many servings do you want? Try 'make it two'."

                self.quantity = request.quantity

                lines = []

                # Recalculate each restaurant's total
                for i, row in enumerate(self.options, 1):

                    cost = row["dish"]["price"] * self.quantity

                    note = (
                        " (over budget)"
                        if cost > self.option_limit
                        else ""
                    )

                    lines.append(
                        f"{i}. {row['restaurant_name']} — ₹{cost}{note}"
                    )

                return "\n".join([
                    f"{self.quantity} servings:",
                    *lines,
                    "Which option should I add?"
                ])

        options, self.options = self.options, []

        # A single dish provides an unambiguous edit target
        single = bool(
            quote and len(quote["items"]) == 1
        )

        # Interpret the customer message using context
        intent = parse(
            text,
            budget=self.budget,
            has_target=single,
            has_preview=quote is not None
        )

        # Prevent approval without an active preview
        if (
            text.strip().casefold() in {
                "yes", "confirm", "haan", "ha"
            }
            and not quote
        ):

            self.suggestions = ["View cart", "Show menu"]
            return "Nothing is awaiting approval. What would you like to do next?"

        # Explicit customer confirmation
        if intent.action == "confirm":

            args = {
                "confirmation_id": quote["confirmation_id"]
            }

            # Include additional approval when required
            if "second_confirmation_id" in quote:

                args["second_confirmation_id"] = (
                    quote["second_confirmation_id"]
                )

            order = await self.tool(
                "place_order",
                **args
            )

            # High-value order requires another customer turn
            if order["status"] == "SECOND_CONFIRMATION_REQUIRED":

                self.pending = {
                    **quote,
                    "second_confirmation_id": (
                        order["second_confirmation_id"]
                    )
                }

                return (
                    f"₹{order['total']} exceeds ₹2,000. "
                    "Confirm once more with yes?"
                )

            if order["status"] != "PLACED":

                raise ToolFailure("place_order")

            # Remember the completed order
            self.removable = None
            self.order_id = order["order_id"]
            self.suggestions = ["My orders", "Place another order"]
            self.browse = {k: v for k, v in self.browse.items() if k in {"allergens", "diet"}}
            self.filters = {}
            self.quantity = 1

            self.limit = self.budget

            return (
                f"Order placed for ₹{order['total']}. "
                f"Order ID {self.order_id}."
            )

        # Customer declines an order
        if intent.action == "decline":

            return (
                "No order placed. "
                "Your cart is unchanged." + (" Say ‘remove it’ to remove the item." if self.removable else "")
            )

        # Handle cart viewing and checkout
        if intent.action in {
            "preview_order",
            "view_cart"
        }:

            cart = await self.tool("view_cart")

            self.remember_item(cart["items"], cart["version"])
            if not cart["items"]:

                return (
                    "Your cart is empty. "
                    "What would you like?"
                )

            if intent.action == "preview_order":

                return await self.preview(
                    cart["version"]
                )

            lines = ", ".join(
                f"{x['quantity']} × {x['name']}"
                for x in cart["items"]
            )

            return (
                f"{lines}. "
                f"Total ₹{cart['total']}."
            )

        # Handle contextual quantity changes
        change = await edit_turn(self, text, intent, quote)

        if change is not None:
            return change

        pick = selection.explicit_pick(selection.normalize(clean(text)))
        if pick:
            self.options = options
            return await self.select(pick.index, pick.quantity)

        # Search for food using authenticated MCP tools
        if intent.action == "search":

            intent, message = await self.refine_search(text, intent)
            if intent is None:
                return message
            return await present(self, Query(intent))

        # Avoid inventing named restaurant matches
        if intent.action == "restaurant_lookup":

            return (
                "I can't verify that restaurant yet. "
                "Which dish would you like?"
            )

        # Ask one clarification when intent is ambiguous
        return "Which dish or cuisine would you like?"

    async def refine_search(self, text, intent):
        return intent, ""
