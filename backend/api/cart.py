from psycopg import OperationalError
from fastapi import APIRouter, Depends, HTTPException

from backend.api.auth import current_user

from backend.schemas.cart import CartEdit

from backend.services.cart_edit import (
    CartError,
    edit_cart
)


router = APIRouter(tags=["Cart"])


@router.post("/api/cart")
def update_cart(
    edit: CartEdit,
    user=Depends(current_user)
):

    try:

        return edit_cart(
            user["user_id"],
            edit
        )

    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail="CART_UNAVAILABLE_CHECK_CART"
        ) from exc

    except CartError as exc:

        raise HTTPException(
            status_code=409,
            detail=str(exc)
        ) from exc
