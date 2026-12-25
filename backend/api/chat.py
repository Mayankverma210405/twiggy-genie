import asyncio
from functools import partial
import logging
import re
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
from backend.api.events import event, stream
from fastapi.responses import StreamingResponse

from backend.genie.engine import Genie
from backend.genie.preferences import menu_terms, usual_dish
from backend.services.cart import view_cart
from backend.services.tracking import order_book
from backend.genie.language import LanguageGenie
from backend.genie.state import load, recovery_state, save

from backend.mcp_server import DOMAIN, handle_mcp


router = APIRouter(
    prefix="/api/chat",
    tags=["Genie"]
)


# Only persist approved conversation fields
FIELDS = (
    "question",
    "meal",
    "change",
    "unverified",
    "removable",
    "browse",
    "offset",
    "result_count",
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


class ReviewItem(BaseModel):
    name: str
    price: int
    quantity: int


class Review(BaseModel):
    restaurant: str
    city: str
    address: str | None
    items: list[ReviewItem]
    # Sessions saved before checkout ETA was introduced can still resume.
    eta_minutes: int | None = None
    total: int
    requires_second_confirmation: bool


# Public response returned to the frontend
class Reply(BaseModel):

    version: int

    reply: str

    tools: list[str]
    suggestions: list[str] = Field(default_factory=list, max_length=3)

    awaiting_confirmation: bool
    awaiting_second_approval: bool = False
    review: Review | None = None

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
        suggestions=state.get("suggestions", []),
        awaiting_confirmation=bool(state.get("pending")),
        awaiting_second_approval=bool((state.get("pending") or {}).get("second_confirmation_id")),
        review=Review.model_validate(state["pending"]) if state.get("pending") else None,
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
async def run_turn(auth, user, state, text, emit=None):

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

                bot = agent(session, user["budget"])
                bot.emit = emit
                bot.order_lookup = partial(run_in_threadpool, order_book, user["user_id"])
                bot.profile = {k: user[k] for k in ("city", "diet", "allergens")}
                if agent is LanguageGenie:
                    bot.cart_lookup = partial(view_cart, user["user_id"])
                bot.vocabulary = await run_in_threadpool(menu_terms)
                if re.search(r"\bmy (?:usual|favou?rite)\b", text, re.I):
                    bot.usual = await run_in_threadpool(usual_dish, user["user_id"])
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
                    # Internal evaluation metadata, never accepted from the client.
                    interpreter="rules" if agent is Genie else "model_enabled",
                    reply=reply,
                    suggestions=bot.suggestions,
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

    reserved = await reserve(body, request, user)
    return await complete(body, user, reserved)


async def reserve(body, request, user):
    # Reject bad credentials and stale versions before HTTP stream headers.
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

    return auth[0], version, state


async def complete(body, user, reserved, emit=None):
    auth, version, state = reserved
    uid = user["user_id"]
    try:

        async with asyncio.timeout(45):

            result = await run_turn(
                auth,
                user,
                state,
                body.message,
                emit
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
            recovery_state(state)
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


# Hold strong references to in-flight work. A browser disconnect must not
# trigger another write or drop the task in the middle of saving a turn.
_active_turns = set()


@router.post("/stream", response_class=StreamingResponse)
async def chat_stream(body: Message, request: Request, user=Depends(current_user)):
    reserved = await reserve(body, request, user)
    queue = asyncio.Queue()
    prefix = ""

    def emit(data):
        nonlocal prefix
        if data["type"] == "delta":
            prefix += data["text"]
        queue.put_nowait(data)

    async def produce():
        try:
            reply = await complete(body, user, reserved, emit)
            # A failed search can replace a provisional filter summary.
            if not reply.reply.startswith(prefix):
                emit({"type": "reset"})
                remainder = reply.reply
            else:
                remainder = reply.reply[len(prefix):]
            for line in remainder.splitlines(keepends=True):
                emit({"type": "delta", "text": line})
            emit({"type": "done", "chat": reply.model_dump(mode="json")})
        except Exception as exc:
            logging.getLogger("uvicorn.error").error("Chat stream failed: %s", type(exc).__name__)
            emit({"type": "error"})

    async def events():
        yield ": connected\n\n"
        while True:
            try:
                data = await asyncio.wait_for(queue.get(), timeout=8)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            yield event(data)
            if data["type"] in {"done", "error"}:
                return

    task = asyncio.create_task(produce())
    _active_turns.add(task)
    task.add_done_callback(_active_turns.discard)
    return stream(events())
