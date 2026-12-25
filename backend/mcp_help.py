"""Documentation only. MCP input types and validation remain authoritative."""

# Illustrations are not identifiers to use for real calls.
FIELDS = {
    "dish_name": ("Dish name only. Omit for discovery by constraints.", "Masala Dosa"),
    "cuisine": ("Catalogue cuisine. Omit if unspecified.", "South Indian"),
    "diet": ("Optional stricter diet. The authenticated profile always applies.", "veg"),
    "allergens": ("Additional exclusions, combined with the profile.", ["peanut", "gluten"]),
    "city": ("Omit to use the delivery city. A different city is rejected.", "Bengaluru"),
    "max_price": ("Inclusive INR per serving. Respect the total for all servings.", 299),
    "max_eta": ("Maximum estimated delivery time in minutes.", 30),
    "min_spice": ("Lowest acceptable spice level out of 5. Use 4 for spicy.", 4),
    "max_spice": ("Highest acceptable spice level out of 5. Use 2 for mild.", 2),
    "sort_by": ("Rank every eligible dish before choosing one per restaurant. Default rating.", "eta"),
    "min_rating": ("Minimum rating out of 5.", 4.0),
    "lat": ("Delivery latitude in degrees. Only with longitude provided by the customer.", 12.97),
    "lng": ("Delivery longitude in degrees. Only with customer-provided latitude.", 77.59),
    "restaurant_id": ("Use a restaurant ID from the catalogue.", "R001"),
    "dish_id": ("Use a returned dish ID. For edits use the existing cart item.", "D0001"),
    "action": ("Add servings, set an absolute quantity, remove or swap a dish.", "set"),
    "replacement_id": ("For swap only, another dish ID from the same restaurant.", "D0002"),
    "additional_items": ("Up to 3 further distinct dishes in one versioned add. No prices.",
                         [{"dish_id": "D0002", "quantity": 1}]),
    "quantity": ("Positive servings for add or set only.", 2),
    "expected_version": ("Latest version from view_cart. Refresh after a conflict.", 0),
}
REFERENCES = {
    "confirmation_id": "Use the exact ID from the active preview after explicit approval.",
    "second_confirmation_id": "Only after a separate second approval. Copy from the challenge.",
    "order_id": "Use the exact ID of the authenticated customer's placed order.",
}


def describe_inputs(model):
    schema = model.model_json_schema()
    for key, field in schema.get("properties", {}).items():
        if key in FIELDS:
            description, example = FIELDS[key]
            field.update(description=description, examples=[example])
        elif key in REFERENCES:
            field["description"] = REFERENCES[key]
    return schema
