from psycopg import OperationalError
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response
)

from fastapi.security import HTTPBearer

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.search import Allergen

from backend.services.auth import (
    create_eval_user,
    resolve_token
)


router = APIRouter(
    prefix="/api",
    tags=["Authentication"]
)


# Read bearer tokens from the Authorization header
bearer = HTTPBearer(auto_error=False)


# Official evaluation profile
class EvalProfile(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    diet: Literal[
        "veg",
        "jain",
        "eggetarian",
        "nonveg"
    ]

    allergens: list[Allergen]

    city: str = Field(
        min_length=1,
        max_length=80
    )

    # Most official sample profiles omit the budget
    budget: int = Field(
        default=500,
        ge=0,
        le=2147483647,
        strict=True
    )


# Mandatory competition endpoint
@router.post("/eval/token")
def eval_token(
    profile: EvalProfile,
    response: Response
):

    response.headers["Cache-Control"] = "no-store"

    try:
        token = create_eval_user(profile)

    except OperationalError as exc:
        raise HTTPException(
            status_code=503,
            detail="EVAL_TOKEN_UNAVAILABLE",
            headers={"Cache-Control": "no-store"}
        ) from exc

    return {"token": token}


# Reusable authentication dependency
def current_user(credentials=Depends(bearer)):

    if credentials:
        user = resolve_token(credentials.credentials)
    else:
        user = None

    if user is None:

        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    return user


# Retrieve the authenticated user's profile
@router.get("/me")
def me(
    response: Response,
    user=Depends(current_user)
):

    response.headers["Cache-Control"] = "no-store"

    return user
