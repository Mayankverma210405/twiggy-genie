from datetime import datetime
from uuid import UUID
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response
)

from psycopg import OperationalError

from pydantic import BaseModel, ConfigDict, Field

from backend.api.auth import current_user
from backend.services.cart_edit import CartError
from backend.services.checkout import preview_order


router = APIRouter(
    prefix="/api/orders",
    tags=["Orders"]
)


class PreviewRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    expected_version: int | None = Field(
        default=None,
        ge=0,
        strict=True
    )


class OrderLine(BaseModel):

    dish_id: str
    name: str
    price: int
    quantity: int


class OrderPreview(BaseModel):

    confirmation_id: UUID

    expires_at: datetime

    cart_version: int

    city: str

    address: str | None

    restaurant_id: str

    restaurant: str

    items: list[OrderLine]

    eta_minutes: int
    location_source: Literal["city_estimate"]
    total: int

    requires_second_confirmation: bool


@router.post(
    "/preview",
    response_model=OrderPreview
)
def preview(
    body: PreviewRequest,
    response: Response,
    user=Depends(current_user)
):

    response.headers["Cache-Control"] = "no-store"

    try:

        return preview_order(
            user["user_id"],
            body.expected_version
        )

    except CartError as exc:

        raise HTTPException(
            status_code=409,
            detail=str(exc)
        ) from exc

    except OperationalError as exc:

        raise HTTPException(
            status_code=503,
            detail="PREVIEW_UNAVAILABLE"
        ) from exc
