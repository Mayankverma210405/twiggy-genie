from typing import Literal

from pydantic import BaseModel, Field


# Represents a single dish returned by our API
class Dish(BaseModel):

    id: str

    name: str

    veg_type: Literal["veg", "egg", "nonveg"]

    jain_friendly: bool

    spice_level: int = Field(ge=0, le=5)

    allergens: list[str]

    price: int = Field(gt=0)

    prep_minutes: int = Field(gt=0)

    rating: float = Field(ge=0, le=5)


# Represents an entire restaurant menu
class Menu(BaseModel):

    id: str

    name: str

    city: str

    cuisine: str

    is_open: bool

    dishes: list[Dish]
