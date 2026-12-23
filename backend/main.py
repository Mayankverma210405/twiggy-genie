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
