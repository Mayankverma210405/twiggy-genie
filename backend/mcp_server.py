import logging

from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import (
    StreamableHTTPSessionManager
)
from mcp.server.transport_security import (
    TransportSecuritySettings
)
from mcp.types import Tool

from psycopg import OperationalError

from pydantic import BaseModel, Field, ValidationError

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse

from backend.main import app as commerce
from backend.schemas.cart import CartEdit
from backend.services.auth import resolve_token
from backend.services.cart import view_cart

from backend.services.cart_edit import (
    CartError,
    edit_cart
)


# Create our MCP server
server = Server("Twiggy Genie")

log = logging.getLogger("uvicorn.error")


# Tools without arguments use this schema
class Empty(BaseModel, extra="forbid"):
    pass


# Input schema for adding a dish
class AddItem(BaseModel, extra="forbid", strict=True):

    dish_id: str = Field(
        pattern=r"^D[0-9]{4}$"
    )

    quantity: int = Field(
        default=1,
        ge=1,
        le=2147483647
    )

    expected_version: int | None = Field(
        default=None,
        ge=0
    )


# Output schema for an individual cart item
class Item(BaseModel):

    dish_id: str
    name: str
    restaurant_id: str
    price: int
    quantity: int


# Output schema for the complete cart
class Cart(BaseModel):

    version: int
    items: list[Item]
    total: int


# Allow MCP clients to discover available tools
@server.list_tools()
async def tools():

    return [
        Tool(
            name="view_cart",
            description=(
                "Read your current shopping cart, "
                "cart version and total in INR."
            ),
            inputSchema=Empty.model_json_schema(),
            outputSchema=Cart.model_json_schema()
        ),

        Tool(
            name="add_to_cart",
            description=(
                "Add a dish to your shopping cart. "
                "Send the current cart version as "
                "expected_version to prevent replay."
            ),
            inputSchema=AddItem.model_json_schema(),
            outputSchema=Cart.model_json_schema()
        )
    ]


# Execute a tool requested by an MCP client
@server.call_tool()
async def call(name, arguments):

    # Retrieve the authenticated identity
    uid = server.request_context.request.state.user_id

    if name not in {"view_cart", "add_to_cart"}:
        raise ValueError("UNKNOWN_TOOL")

    # Validate the supplied arguments
    try:

        model = Empty if name == "view_cart" else AddItem

        data = model.model_validate(arguments)

    except ValidationError:
        raise ValueError("INVALID_ARGUMENTS") from None

    try:

        if name == "view_cart":

            result = await run_in_threadpool(
                view_cart,
                uid
            )

        else:

            # Reuse our existing cart validation
            edit = CartEdit(
                action="add",
                **data.model_dump()
            )

            result = await run_in_threadpool(
                edit_cart,
                uid,
                edit
            )

        # Validate the outgoing response
        return Cart.model_validate(
            result
        ).model_dump(mode="json")

    except CartError as exc:

        raise ValueError(str(exc)) from None

    except OperationalError:

        raise ValueError(
            "CART_UNAVAILABLE_CHECK_CART"
        ) from None

    except Exception:

        log.exception("MCP cart tool failed")

        raise ValueError(
            "CART_TOOL_FAILED"
        ) from None


# Restrict this development server to local hosts
security = TransportSecuritySettings(

    allowed_hosts=[
        "127.0.0.1:8001",
        "localhost:8001"
    ],

    allowed_origins=[
        "http://127.0.0.1:8001",
        "http://localhost:8001"
    ]
)


# Route requests between FastAPI and MCP
async def app(scope, receive, send):

    # Preserve existing commerce API endpoints
    if (
        scope["type"] != "http"
        or scope["path"] != "/mcp"
    ):

        return await commerce(
            scope,
            receive,
            send
        )

    request = Request(scope)

    # Reject duplicate authorization headers
    values = request.headers.getlist(
        "authorization"
    )

    parts = (
        values[0].split()
        if len(values) == 1
        else []
    )

    user = None

    # Authenticate the bearer token
    if (
        len(parts) == 2
        and parts[0].lower() == "bearer"
    ):

        try:

            user = await run_in_threadpool(
                resolve_token,
                parts[1]
            )

        except OperationalError:

            error = JSONResponse(
                {"detail": "AUTH_UNAVAILABLE"},
                status_code=503
            )

            return await error(
                scope,
                receive,
                send
            )

    # Reject invalid or missing tokens
    if not user:

        error = JSONResponse(
            {"detail": "Unauthorized"},
            status_code=401,
            headers={
                "WWW-Authenticate": "Bearer"
            }
        )

        return await error(
            scope,
            receive,
            send
        )

    # Keep identity isolated to this request
    request.state.user_id = user["user_id"]

    # Create stateless MCP HTTP transport
    manager = StreamableHTTPSessionManager(
        server,
        stateless=True,
        json_response=True,
        security_settings=security
    )

    async with manager.run():

        await manager.handle_request(
            scope,
            receive,
            send
        )
