from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response
)

from psycopg import OperationalError

from pydantic import BaseModel, ConfigDict

from backend.api.auth import current_user
from backend.services.cart_edit import CartError
from backend.services.placement import place_order


router = APIRouter(
    prefix="/api/orders",
    tags=["Orders"]
)


class PlaceRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    confirmation_id: UUID

    second_confirmation_id: UUID | None = None


class PlaceResult(BaseModel):

    status: str

    total: int

    order_id: UUID | None = None

    second_confirmation_id: UUID | None = None


@router.post(
    "/place",
    response_model=PlaceResult,
    response_model_exclude_none=True
)
def place(
    body: PlaceRequest,
    response: Response,
    user=Depends(current_user)
):

    response.headers["Cache-Control"] = "no-store"

    try:

        return place_order(
            user["user_id"],
            body.confirmation_id,
            body.second_confirmation_id
        )

    except CartError as exc:

        raise HTTPException(
            status_code=409,
            detail=str(exc)
        ) from exc

    except OperationalError as exc:

        raise HTTPException(
            status_code=503,
            detail="CHECK_ORDER_BEFORE_RETRY"
        ) from exc
