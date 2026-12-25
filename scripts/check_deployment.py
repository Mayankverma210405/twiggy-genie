"""Wait for the frontend and API to update, then exercise one isolated demo."""
import argparse
import re
import subprocess
import sys
import time

import httpx

from scripts.verify_inspector import TARGETS


def check_bundle(client, revision=None):
    if revision:
        current = client.get("/health").raise_for_status().json().get("revision")
        if current != revision:
            return f"Expected revision {revision}, found {current or 'no revision'}"
    paths = client.get("/openapi.json").raise_for_status().json()["paths"]
    for path in ("/api/chat/stream", "/api/orders/{order_id}/events", "/api/orders", "/api/orders/events"):
        if path not in paths:
            return f"API is missing {path}"
    home = client.get("/").raise_for_status()
    match = re.search(r'src="(/assets/[\w.-]+\.js)"', home.text)
    if not match:
        return "No Vite entry script on the homepage"
    bundle = client.get(match[1]).raise_for_status().text
    if not all(word in bundle for word in ("chat/stream", "Dictate message", "Read aloud", "wrap follow-ups", "Refresh orders", "Reset this tab")):
        return "Frontend is missing the streaming, voice, follow-up, order or session controls"
    print("PASS streaming API routes and frontend bundle", match[1])
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=TARGETS, default="local")
    parser.add_argument("--wait", type=int, default=0, help="Seconds to wait for the release")
    parser.add_argument("--revision", help="Require a specific 12-character Git revision")
    args = parser.parse_args()
    if args.revision and not re.fullmatch(r"[0-9a-f]{12}", args.revision):
        parser.error("Expected 12 lowercase hex digits")
    deadline = time.monotonic() + args.wait
    with httpx.Client(base_url=TARGETS[args.target], timeout=15, trust_env=False,
                      headers={"Cache-Control": "no-cache"}) as client:
        while True:
            try:
                reason = check_bundle(client, args.revision)
            except httpx.HTTPStatusError as exc:
                reason = f"HTTP {exc.response.status_code} on {exc.request.url.path}"
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                reason = type(exc).__name__
            if reason is None:
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SystemExit(f"Release not verified. {reason}. Check the deployment source and logs.")
            print("Waiting for deployment.", reason, flush=True)
            time.sleep(min(10, remaining))

    # Only the read-only deployment probe above retries. Never replay a chat write.
    for path in ("/api/chat", "/mcp"):
        with httpx.Client(base_url=TARGETS[args.target], timeout=20, trust_env=False) as client:
            status = client.get(path).status_code
            if status != 401:
                raise SystemExit(f"Expected 401 on {path}, got {status}")
    print("PASS unauthenticated chat and MCP requests rejected", flush=True)
    command = [sys.executable, "-m", "scripts.smoke_stream", "--target", args.target, "--browse-only"]
    raise SystemExit(subprocess.run(command).returncode)


if __name__ == "__main__":
    main()
