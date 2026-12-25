from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.schemas.catalogue import Dish


# Official allergen vocabulary
Allergen = Literal[
    "peanut",
    "tree_nut",
    "dairy",
    "egg",
    "soy",
    "gluten",
    "shellfish"
]


# Search parameters received from the client
class SearchFilters(BaseModel):

    # Reject unexpected parameters
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    city: str = Field(min_length=1, max_length=80)

    diet: Literal["veg", "jain", "eggetarian", "nonveg"]

    allergens: list[Allergen] = Field(default_factory=list)

    cuisine: str | None = None

    dish_name: str | None = None

    max_price: int | None = Field(None, ge=0)

    sort_by: Literal["rating", "price", "eta"] = "rating"

    min_rating: float = Field(0, ge=0, le=5)

    min_spice: int = Field(0, ge=0, le=5)

    max_spice: int = Field(5, ge=0, le=5)

    max_eta: int | None = Field(None, ge=0)

    lat: float | None = Field(None, ge=-90, le=90)

    lng: float | None = Field(None, ge=-180, le=180)


    # Validate relationships between parameters
    @model_validator(mode="after")
    def check_filters(self):

        if (self.lat is None) != (self.lng is None):
            raise ValueError(
                "Supply both lat and lng, or omit both"
            )

        if self.min_spice > self.max_spice:
            raise ValueError("Invalid spice range")

        return self


# A single restaurant recommendation
class Match(BaseModel):

    restaurant_id: str

    restaurant_name: str

    cuisine: str

    restaurant_rating: float

    dish: Dish

    distance_km: float

    eta_minutes: int

    location_source: Literal[
        "coordinates",
        "city_estimate"
    ]
