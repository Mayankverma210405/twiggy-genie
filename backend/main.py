import os
import re
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from backend.api.cart import router as cart_router
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from backend.api.accounts import router as accounts_router
from backend.api.auth import router as auth_router
from backend.api.search import router as search_router
from backend.api.catalogue import router as catalogue_router
from fastapi import FastAPI

# Create the main FastAPI application
app = FastAPI(
    title="Twiggy Commerce API",
    description="Commerce backend for Twiggy Genie",
    version="0.1.0"
)


# Serve the Vite build alongside the existing API and MCP gateway.
WEB_DIR = Path(__file__).resolve().parents[1] / "frontend" / "dist"

if (WEB_DIR / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")

    @app.get("/genie.svg", include_in_schema=False)
    def genie_icon():
        return FileResponse(WEB_DIR / "genie.svg")


@app.get("/")
def root():
    if (WEB_DIR / "index.html").is_file():
        return FileResponse(
            WEB_DIR / "index.html",
            headers={"Cache-Control": "no-cache"}
        )

    return {
        "application": "Twiggy Genie",
        "version": "0.1.0",
        "status": "running"
    }


# Health check endpoint
@app.get("/health")
def health_check():
    revision = os.getenv("VERCEL_GIT_COMMIT_SHA", "")
    return {
        "revision": revision[:12] if re.fullmatch(r"[0-9a-f]{40}", revision) else None,
        "status": "healthy",
        "service": "twiggy-commerce-api"
    }


# Register restaurant and menu endpoints
app.include_router(catalogue_router)

# Register restaurant search endpoint
app.include_router(search_router)

# Register authentication endpoints
app.include_router(auth_router)

# Register customer accounts and shopping carts
app.include_router(accounts_router)


# Avoid returning sensitive request values in validation errors
@app.exception_handler(RequestValidationError)
async def safe_validation_errors(request, exc):

    errors = [
        {
            "loc": error["loc"],
            "type": error["type"]
        }
        for error in exc.errors()
    ]

    return JSONResponse(
        status_code=422,
        content={"detail": errors}
    )

# Register authenticated cart mutations
app.include_router(cart_router)

from backend.api.orders import router as orders_router

app.include_router(orders_router)

from backend.api.placement import router as placement_router

app.include_router(placement_router)

from backend.api.tracking import router as tracking_router

app.include_router(tracking_router)

# Register authenticated conversational ordering
from backend.api.chat import router as chat_router

app.include_router(chat_router)
