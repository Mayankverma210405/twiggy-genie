"""Server-sent events consumed by authenticated fetch, without tokens in URLs."""
import json

from fastapi.responses import StreamingResponse


def event(payload):
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


def stream(events):
    return StreamingResponse(
        events, media_type="text/event-stream",
        headers={"Cache-Control": "private, no-store, no-transform", "X-Accel-Buffering": "no"},
    )
