from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CartEdit(BaseModel):

    # Reject unexpected inputs such as forged prices
    model_config = ConfigDict(extra="forbid")

    action: Literal[
        "add",
        "set",
        "remove",
        "swap",
        "clear"
    ]

    dish_id: str | None = Field(
        None,
        pattern=r"^D[0-9]{4}$"
    )

    replacement_id: str | None = Field(
        None,
        pattern=r"^D[0-9]{4}$"
    )

    quantity: int | None = Field(
        None,
        strict=True,
        ge=1,
        le=2147483647
    )

    expected_version: int | None = Field(
        None,
        strict=True,
        ge=0
    )


    @model_validator(mode="after")
    def validate_action(self):

        if (self.action == "clear") != (self.dish_id is None):
            raise ValueError("Only clear omits dish_id")

        if (self.action == "swap") != (
            self.replacement_id is not None
        ):
            raise ValueError(
                "Only swap requires replacement_id"
            )

        if self.action == "set" and self.quantity is None:
            raise ValueError("Set requires quantity")

        if (
            self.quantity is not None
            and self.action not in ("add", "set")
        ):
            raise ValueError(
                "Only add and set accept quantity"
            )

        return self
