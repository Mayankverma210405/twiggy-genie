"""Check the actual HTTP endpoint with the independent MCP Inspector CLI.

Creates one evaluation identity. Optional local checkout places and cancels one simulated order.
The temporary session config is deleted on exit. No credentials in CLI arguments.
"""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from urllib.error import URLError, HTTPError
from urllib.request import Request, urlopen

TARGETS = {
    "local": "http://127.0.0.1:8001",
    "production": "https://twiggy-genie-omega-gules.vercel.app",
}
TOOLS = {
    "search_restaurants", "get_menu", "view_cart", "add_to_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}


def inspector(config, method, *args):
    run = subprocess.run(
        ["mcp-inspector", "--cli", "--config", str(config), "--server", "twiggy",
         "--format", "json", "--method", method, *args],
        capture_output=True, text=True, timeout=60
    )
    if run.returncode:
        raise SystemExit(f"Inspector {method} exited {run.returncode}. Check server logs and CLI version.")
    data = json.loads(run.stdout)
    return data.get('result',data)


def check(ok, message):
    if not ok:
        raise SystemExit(message)


def simulated_checkout(config):
    """An explicit local-only fixture acts as the approving user."""
    def call(name, **fields):
        args = []
        for key, value in fields.items():
            args.extend(["--tool-arg", f"{key}={value}"])
        result = inspector(config, "tools/call", "--tool-name", name, *args)
        check(not result.get("isError"), name + " failed")
        print("PASS", name)
        return result["structuredContent"]

    rows = call("search_restaurants", dish_name="Mysore Masala Dosa")["matches"]
    check(rows, "No eligible choice")
    dish = rows[0]["dish"]
    check(dish["veg_type"] == "veg" and dish["price"] <= 500, "Unexpected recommendation")
    cart = call("add_to_cart", dish_id=dish["id"], expected_version=0, quantity=1)
    quote = call("preview_order", expected_version=cart["version"])
    check(quote["total"] == dish["price"] == cart["total"] and
          len(quote["items"]) == 1 and quote["items"][0]["dish_id"] == dish["id"] and
          quote["items"][0]["quantity"] == 1, "Quote mismatch")
    print("Fixture approved one", dish["name"], "for INR", quote["total"])
    order = call("place_order", confirmation_id=quote["confirmation_id"])
    check(order["status"] == "PLACED", "No placement")
    status = call("track_order", order_id=order["order_id"])
    check(status["total"] == cart["total"] and status["can_cancel"], "Unexpected tracked order")
    cancelled = call("cancel_order", order_id=order["order_id"])
    check(cancelled["status"] == "CANCELLED", "Cancellation failed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=TARGETS, default="local")
    parser.add_argument("--local-checkout", action="store_true", help="Place and cancel a local simulated order")
    args = parser.parse_args()
    if args.local_checkout and args.target != "local":
        parser.error("--local-checkout is restricted to the local API")
    base = TARGETS[args.target]
    check(shutil.which("mcp-inspector"), "Install MCP Inspector 2.20.0 as described in README.")
    print("Target", base)
    try:
        with urlopen(base + "/mcp", timeout=30):
            raise SystemExit("Expected bearer authentication")
    except HTTPError as error:
        check(error.code == 401, f"Expected 401, got {error.code}")
    profile = {"diet": "veg", "city": "Bengaluru", "allergens": [], "budget": 500}
    request = Request(base + "/api/eval/token", data=json.dumps(profile).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=30) as response:
        data = json.load(response)
    check(set(data) == {"token"} and isinstance(data["token"], str) and data["token"],
          "Unexpected evaluation token response")
    with tempfile.TemporaryDirectory() as directory:
        config = Path(directory) / "mcp.json"
        config.touch(mode=0o600)
        config.write_text(json.dumps({"mcpServers": {"twiggy": {
            "type": "http", "url": base + "/mcp",
            "headers": {"Authorization": "Bearer " + data["token"]},
        }}}))
        tools = inspector(config, "tools/list")["tools"]
        check(len(tools) == 8 and {t["name"] for t in tools} == TOOLS, "Wrong tool list")
        check(all(t.get("inputSchema") and t.get("outputSchema") for t in tools), "Missing schemas")
        print("PASS 8 typed tools", ", ".join(sorted(TOOLS)))
        for tool, params in [("view_cart", []), ("get_menu", ["--tool-arg", "restaurant_id=R001"])]:
            result = inspector(config, "tools/call", "--tool-name", tool, *params)
            check(not result.get("isError"), tool + " failed")
            body = result["structuredContent"]
            if tool == "view_cart":
                check(body["items"] == [] and body["total"] == 0, "New cart was not empty")
            else:
                check(body["id"] == "R001" and any(d["id"] == "D0001" for d in body["dishes"]),
                      "Reference dish missing")
                check(all(d["veg_type"] == "veg" and d["price"] <= 500 for d in body["dishes"]),
                      "Profile filters failed")
            print("PASS", tool)
        if args.local_checkout:
            simulated_checkout(config)


if __name__ == "__main__":
    try:
        main()
    except (URLError, TimeoutError, subprocess.TimeoutExpired, KeyError, ValueError) as exc:
        raise SystemExit("Verification failed: " + type(exc).__name__) from None
