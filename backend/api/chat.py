import asyncio
import logging
import os

import httpx

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response
)

from mcp import ClientSession

from mcp.client.streamable_http import (
    streamable_http_client
)

from pydantic import BaseModel, Field

from starlette.concurrency import run_in_threadpool

from backend.api.auth import current_user

from backend.genie.engine import Genie
from backend.genie.language import LanguageGenie
from backend.genie.state import load, save

from backend.mcp_server import DOMAIN, handle_mcp


router = APIRouter(
    prefix="/api/chat",
    tags=["Genie"]
)


# Only persist approved conversation fields
FIELDS = (
    "options",
    "quantity",
    "option_limit",
    "option_filters",
    "filters",
    "travel",
    "limit",
    "pending",
    "order_id"
)


# Incoming chat request
class Message(
    BaseModel,
    extra="forbid",
    str_strip_whitespace=True
):

    message: str = Field(
        min_length=1,
        max_length=500
    )

    version: int = Field(
        ge=0,
        strict=True
    )


# Public response returned to the frontend
class Reply(BaseModel):

    version: int

    reply: str

    tools: list[str]

    awaiting_confirmation: bool

    last_order_id: str | None


# Do not expose internal confirmation IDs
def public(version, state):

    default = (
        "What would you like?"
        if not version
        else "Check your cart and orders before retrying."
    )

    return Reply(
        version=version,
        reply=state.get("reply", default),
        tools=state.get("tools", []),
        awaiting_confirmation=bool(state.get("pending")),
        last_order_id=state.get("order_id")
    )


# Resume the authenticated customer's conversation
@router.get("")
def resume(
    response: Response,
    user=Depends(current_user)
) -> Reply:

    response.headers["Cache-Control"] = "no-store"

    return public(*load(user["user_id"]))


# Execute one conversation turn
async def run_turn(auth, budget, state, text):

    # Communicate with our MCP server internally
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=handle_mcp),
        headers={"Authorization": auth},
        trust_env=False
    ) as client:

        async with streamable_http_client(
            f"https://{DOMAIN}/mcp",
            http_client=client
        ) as (read, write, _):

            async with ClientSession(read, write) as session:

                await session.initialize()

                # Enable AI when credentials are configured
                agent = (
                    LanguageGenie
                    if os.getenv("GROQ_API_KEY")
                    else Genie
                )

                bot = agent(session, budget)

                # Restore previous conversation state
                for key in FIELDS:

                    if key in state:
                        setattr(bot, key, state[key])

                # Process the customer's message
                reply = await bot.reply(text)

                # Store only approved conversation fields
                result = {
                    key: getattr(bot, key)
                    for key in FIELDS
                    if hasattr(bot, key)
                }

                result.update(
                    reply=reply,
                    tools=bot.trace
                )

                return result


# Receive an authenticated chat message
@router.post("")
async def chat(
    body: Message,
    request: Request,
    response: Response,
    user=Depends(current_user)
) -> Reply:

    response.headers["Cache-Control"] = "no-store"

    auth = request.headers.getlist("authorization")

    if len(auth) != 1:
        raise HTTPException(401, "INVALID_AUTH")

    uid = user["user_id"]

    # Reserve the next conversation version
    version, state = await run_in_threadpool(
        load,
        uid,
        body.version
    )

    try:

        async with asyncio.timeout(45):

            result = await run_turn(
                auth[0],
                user["budget"],
                state,
                body.message
            )

    except Exception as exc:

        # Avoid logging tokens or customer messages
        logging.getLogger("uvicorn.error").error(
            "Chat failed: %s",
            type(exc).__name__
        )

        # Clear uncertain approval state
        await run_in_threadpool(
            save,
            uid,
            version,
            {}
        )

        raise HTTPException(
            503,
            "CHECK_CART_AND_ORDERS"
        ) from None

    # Persist the completed turn
    await run_in_threadpool(
        save,
        uid,
        version,
        result
    )

    return public(version, result)
