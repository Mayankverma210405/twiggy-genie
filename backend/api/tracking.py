import asyncio
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from backend.api.events import event, stream
from datetime import datetime
from typing import Literal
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
from backend.api.orders import OrderLine

from backend.services.tracking import (
    OrderNotFound,
    TooLateToCancel,
    track_order,
    cancel_order
)


router = APIRouter(
    prefix="/api/orders",
    tags=["Orders"]
)


class OrderStatus(BaseModel):

    order_id: UUID

    status: Literal[
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
        "CANCELLED"
    ]

    placed_at: datetime

    restaurant: str

    items: list[OrderLine]

    total: int

    can_cancel: bool


class CancelRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    order_id: UUID


# Shared error handling for order operations
def run_action(action, user, order_id, response):

    response.headers["Cache-Control"] = "no-store"

    try:

        return action(
            user["user_id"],
            order_id
        )

    except OrderNotFound as exc:

        raise HTTPException(
            status_code=404,
            detail="ORDER_NOT_FOUND"
        ) from exc

    except TooLateToCancel as exc:

        raise HTTPException(
            status_code=409,
            detail="TOO_LATE_TO_CANCEL"
        ) from exc

    except OperationalError as exc:

        raise HTTPException(
            status_code=503,
            detail="ORDER_SERVICE_UNAVAILABLE"
        ) from exc


@router.get(
    "/{order_id}",
    response_model=OrderStatus
)
def track(
    order_id: UUID,
    response: Response,
    user=Depends(current_user)
):

    return run_action(
        track_order,
        user,
        order_id,
        response
    )


@router.post(
    "/cancel",
    response_model=OrderStatus
)
def cancel(
    body: CancelRequest,
    response: Response,
    user=Depends(current_user)
):

    return run_action(
        cancel_order,
        user,
        body.order_id,
        response
    )


@router.get("/{order_id}/events", response_class=StreamingResponse)
async def order_events(order_id: UUID, response: Response, user=Depends(current_user)):
    async def snapshot():
        raw = await run_in_threadpool(run_action, track_order, user, order_id, response)
        return OrderStatus.model_validate(raw).model_dump(mode="json")

    # Verify ownership first so an unknown or foreign order returns HTTP 404.
    initial = await snapshot()

    async def updates():
        current = initial
        last = None
        # Short streams allow re-authentication and work on bounded runtimes.
        # No connection is checked out between reads.
        for tick in range(7):
            if tick:
                await asyncio.sleep(3)
                try:
                    current = await snapshot()
                except HTTPException:
                    yield event({"type": "error"})
                    return
            if current["status"] != last:
                last = current["status"]
                yield event({"type": "order", "order": current})
                if last in {"CANCELLED", "DELIVERED"}:
                    return
            elif tick % 3 == 0:
                yield ": keep-alive\n\n"

    return stream(updates())
