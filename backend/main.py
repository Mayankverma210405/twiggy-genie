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


# Basic information about our application
@app.get("/")
def root():
    return {
        "application": "Twiggy Genie",
        "version": "0.1.0",
        "status": "running"
    }


# Health check endpoint
@app.get("/health")
def health_check():
    return {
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
