import json
import sys
import time

from urllib.error import HTTPError
from urllib.request import Request, urlopen


base = sys.argv[1].rstrip("/")

if not (
    base.startswith("https://")
    or base == "http://127.0.0.1:8000"
):
    raise SystemExit("Use HTTPS for the deployed API")

token = None


def open_checked(req):
    from urllib.error import URLError

    try:
        return urlopen(req, timeout=30)

    except (URLError, ConnectionResetError) as exc:

        reason = getattr(exc, "reason", exc)

        # Never automatically replay a write
        if req.get_method() != "GET":
            raise

        # Only retry connection resets
        if not isinstance(reason, ConnectionResetError):
            raise

        print(
            "WARNING: GET connection reset. Retrying once.",
            file=sys.stderr
        )

        time.sleep(0.3)

        return urlopen(req, timeout=30)


def call(path, body=None, expected=200):

    headers = {
        "Content-Type": "application/json"
    }

    data = (
        None if body is None
        else json.dumps(body).encode()
    )

    req = Request(
        base + path,
        data=data,
        headers=headers
    )

    if token:
        req.add_unredirected_header(
            "Authorization",
            "Bearer " + token
        )

    start = time.perf_counter()

    try:
        response = open_checked(req)

    except HTTPError as exc:
        response = exc

    with response:

        elapsed = time.perf_counter() - start

        print(
            req.get_method(),
            path,
            response.code,
            round(elapsed, 3),
            "s"
        )

        if response.code != expected:
            raise SystemExit(f"Expected HTTP {expected}")

        return json.load(response)


print("========== TWIGGY API SMOKE TEST ==========")

# Check service availability
call("/health")

# Reject unauthenticated cart access
call("/api/cart", expected=401)

# Create a fresh evaluation customer
token = call("/api/eval/token", {
    "city": "Bengaluru",
    "diet": "veg",
    "allergens": [],
    "budget": 1000
})["token"]

# Reject non-vegetarian food
blocked = call(
    "/api/cart",
    {"action": "add", "dish_id": "D0002"},
    409
)

if blocked.get("detail") != "DIET":
    raise SystemExit("Wrong rejection reason")

# Add a valid vegetarian dish
cart = call("/api/cart", {
    "action": "add",
    "dish_id": "D0001",
    "expected_version": 0
})

# Preview the order
quote = call("/api/orders/preview", {
    "expected_version": cart["version"]
})

if quote["total"] != 343:
    raise SystemExit("Wrong preview total")

# Place the order
approval = {
    "confirmation_id": quote["confirmation_id"]
}

order = call("/api/orders/place", approval)

if order["status"] != "PLACED":
    raise SystemExit("Unexpected order status")

# Verify duplicate protection
replay = call("/api/orders/place", approval, 409)

if replay.get("detail") != "CONFIRMATION_USED":
    raise SystemExit("Unexpected replay result")

oid = order["order_id"]

# Track and cancel the order
call("/api/orders/" + oid)

call("/api/orders/cancel", {
    "order_id": oid
})

result = call("/api/orders/" + oid)

if result["status"] != "CANCELLED":
    raise SystemExit("Cancellation failed")

print()
print("PASS: Commerce API smoke test")
