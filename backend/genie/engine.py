import re
from backend.genie.edits import edit_turn

from backend.genie.intent import parse, preference_summary


# Represents a failed MCP tool operation
class ToolFailure(Exception):
    pass


class Genie:
    """One conversation per authenticated MCP session."""

    def __init__(self, session, budget):

        # Authenticated MCP client session
        self.session = session

        # Customer's default spending limit
        self.budget = budget

        # Current ordering constraints
        self.limit = budget
        self.option_limit = budget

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

        # MCP calls made during the current message
        self.trace = []


    async def tool(self, name, **args):

        # Record the tool call for observability
        self.trace.append(name)

        # Execute an actual MCP tool
        result = await self.session.call_tool(
            name,
            args
        )

        # Reject unsuccessful or malformed responses
        if result.isError or result.structuredContent is None:

            raise ToolFailure(name)

        return result.structuredContent


    async def preview(self, version):

        # Generate a trusted server-side preview
        quote = await self.tool(
            "preview_order",
            expected_version=version
        )

        # Recheck the conversational spending limit
        if quote["total"] > self.limit:

            return (
                "This cart exceeds your limit. "
                "What would you like to change?"
            )

        # Build a readable summary for the customer
        lines = ", ".join(
            f"{i['quantity']} × {i['name']} "
            f"(₹{i['price']} each)"
            for i in quote["items"]
        )

        # Store the preview for the next conversation turn
        self.pending = quote

        return (
            f"{quote['restaurant']} — {lines}. "
            f"Total ₹{quote['total']}. "
            "Place this order? Reply yes or no."
        )


    async def reply(self, text):

        # Reset tool tracing for each user message
        self.trace = []

        try:

            return await self.decide(text)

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

            return (
                "There is no active preview. "
                "Would you like to review your cart?"
            )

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
            self.order_id = order["order_id"]

            self.limit = self.budget

            return (
                f"Order placed for ₹{order['total']}. "
                f"Order ID {self.order_id}."
            )

        # Customer declines an order
        if intent.action == "decline":

            return (
                "No order placed. "
                "Your cart is unchanged."
            )

        # Handle cart viewing and checkout
        if intent.action in {
            "preview_order",
            "view_cart"
        }:

            cart = await self.tool("view_cart")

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

        pick = re.fullmatch(
            r"(?:option\s*)?([1-3])",
            text.strip().lower()
        )

        if pick:

            index = int(pick[1]) - 1

            if index >= len(options):

                self.options = options

                return "Which available dish would you like?"

            # Retrieve trusted current cart state
            cart = await self.tool("view_cart")

            if cart["items"]:

                return (
                    "Your cart already contains food. "
                    "Would you like to view your cart?"
                )

            # Use the previously retrieved dish ID
            dish = options[index]["dish"]

            # Check the updated quantity against the original budget
            if dish["price"] * self.quantity > self.option_limit:

                self.options = options

                return (
                    "That exceeds your limit. "
                    "Choose another option or reduce the quantity."
                )


            cart = await self.tool(
                "add_to_cart",
                dish_id=dish["id"],
                quantity=self.quantity,
                expected_version=cart["version"]
            )

            self.limit = self.option_limit
            self.filters = self.option_filters
            self.travel = options[index]["eta_minutes"] - dish["prep_minutes"]

            # Always display a preview before ordering
            return await self.preview(
                cart["version"]
            )

        # Search for food using authenticated MCP tools
        if intent.action == "search":

            # Verify explicit dish and allergen requests first
            dish = intent.filters.get(
                "dish_name", ""
            ).strip().casefold()

            results = None
            direct_match = False

            if dish and intent.filters.get("allergens"):

                results = await self.tool(
                    "search_restaurants",
                    **intent.filters
                )

                # Only trust an exact eligible catalogue match
                direct_match = any(
                    row["dish"]["name"].strip().casefold() == dish
                    for row in results["matches"]
                )

            # Use AI when the request still needs interpretation
            if not direct_match:

                previous = intent.filters.copy()

                intent, message = await self.refine_search(
                    text,
                    intent
                )

                if intent is None:
                    return message

                # Avoid repeating an identical search
                if results is None or intent.filters != previous:

                    results = await self.tool(
                        "search_restaurants",
                        **intent.filters
                    )

            matches = results["matches"]
            self.options = matches[:3]
            summary = preference_summary(intent)
            if not self.options:
                if summary:
                    return (
                        f"I found no matches for these filters in your city.\n{summary}\n"
                        "Would you like to change the price or delivery time?"
                    )
                return "No eligible match. Would you like a different dish?"

            self.quantity = intent.quantity
            self.option_filters = intent.filters.copy()

            self.option_limit = (
                intent.filters["max_price"]
                * self.quantity
            )

            # Generate customer-facing recommendations
            lines = [

                f"{i}. {self.quantity} × "
                f"{m['dish']['name']} "
                f"from {m['restaurant_name']} "
                f"— ₹{self.quantity * m['dish']['price']}, "
                f"{m['eta_minutes']} min"

                for i, m in enumerate(
                    self.options,
                    1
                )
            ]

            if summary:
                total = len(matches)
                noun = "restaurant" if total == 1 else "restaurants"
                heading = f"I found {total} matching {noun}."
                if total > len(self.options):
                    heading += f" Here are the top {len(self.options)}."
                lines = [heading, summary, *lines]

            return "\n".join(lines + ["Which option should I add?"])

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
