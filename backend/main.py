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
