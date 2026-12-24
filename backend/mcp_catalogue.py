from typing import Literal

from pydantic import BaseModel, Field

from backend.schemas.catalogue import Menu

from backend.schemas.search import (
    Match,
    SearchFilters
)

from backend.services.cart_edit import (
    CartError,
    validate_basket
)

from backend.services.catalogue import get_menu

from backend.services.search import search_restaurants


# The authenticated profile supplies default city and diet
class SearchInput(SearchFilters):

    city: str | None = Field(
        None,
        min_length=1,
        max_length=80
    )

    diet: Literal[
        "veg",
        "jain",
        "eggetarian",
        "nonveg"
    ] | None = None


# Structured restaurant search output
class SearchResult(BaseModel):

    matches: list[Match]


# Menu lookup input
class MenuInput(BaseModel, extra="forbid"):

    restaurant_id: str = Field(
        pattern=r"^R[0-9]{3}$"
    )


# Ordered from most restrictive to least restrictive
# according to the project's existing diet rules
DIETS = (
    "jain",
    "veg",
    "eggetarian",
    "nonveg"
)


def search_for_user(user, data):

    # Use the authenticated delivery city
    city = user["city"].strip()

    if (
        data.city
        and data.city.casefold() != city.casefold()
    ):
        raise CartError("WRONG_CITY")

    # The requested diet may only narrow the saved diet
    diet = min(
        user["diet"],
        data.diet or user["diet"],
        key=DIETS.index
    )

    # Respect the customer's maximum budget
    price = user["budget"]

    if data.max_price is not None:

        price = min(
            price,
            data.max_price
        )

    # Combine saved and requested allergen exclusions
    allergens = sorted(
        set(user["allergens"]).union(
            data.allergens
        )
    )

    # Build a validated search request
    filters = SearchFilters.model_validate({
        **data.model_dump(),
        "city": city,
        "diet": diet,
        "allergens": allergens,
        "max_price": price
    })

    # Reuse our existing search and ETA engine
    return {
        "matches": search_restaurants(filters)
    }


def menu_for_user(user, data):

    # Retrieve the original database-backed menu
    menu = get_menu(data.restaurant_id)

    if menu is None:
        raise CartError("RESTAURANT_NOT_FOUND")

    if menu.city.casefold() != user["city"].casefold():
        raise CartError("WRONG_CITY")

    allowed = []

    # Return only eligible menu items
    for dish in menu.dishes:

        row = dict(
            dish.model_dump(),
            restaurant_id=menu.id,
            city=menu.city,
            is_open=menu.is_open
        )

        try:

            # Reuse the same guardrails as cart mutations
            validate_basket(
                user,
                {dish.id: 1},
                {dish.id: row}
            )

        except CartError as exc:

            if str(exc) not in {
                "DIET",
                "ALLERGEN",
                "BUDGET",
                "CLOSED"
            }:
                raise

            continue

        allowed.append(dish)

    return menu.model_copy(
        update={"dishes": allowed}
    )
