from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response
)

from psycopg.errors import UniqueViolation

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr
)

from backend.api.auth import EvalProfile, current_user

from backend.services.accounts import register, login

from backend.services.cart import view_cart


router = APIRouter(prefix="/api")


# Username and password validation

class Credentials(BaseModel):

    model_config = ConfigDict(extra="forbid")

    username: str = Field(
        pattern=r"^[A-Za-z0-9_]{3,40}$"
    )

    password: SecretStr = Field(
        min_length=12,
        max_length=128
    )


# Extend the evaluation profile with a delivery address

class DeliveryProfile(EvalProfile):

    address: str = Field(
        min_length=1,
        max_length=300
    )


# Signup request

class Signup(Credentials):

    profile: DeliveryProfile


# Register a new account

@router.post(
    "/signup",
    status_code=201,
    tags=["Authentication"]
)
def signup(data: Signup, response: Response):

    response.headers["Cache-Control"] = "no-store"

    try:

        token = register(
            data.username,
            data.password.get_secret_value(),
            data.profile
        )

    except UniqueViolation:

        raise HTTPException(
            409,
            "Username unavailable"
        ) from None

    return {"token": token}


# Login to an existing account

@router.post(
    "/login",
    tags=["Authentication"]
)
def sign_in(data: Credentials, response: Response):

    response.headers["Cache-Control"] = "no-store"

    token = login(
        data.username,
        data.password.get_secret_value()
    )

    if token is None:

        raise HTTPException(
            401,
            "Invalid username or password"
        )

    return {"token": token}


# Retrieve the authenticated user's cart

@router.get(
    "/cart",
    tags=["Cart"]
)
def cart(
    response: Response,
    user=Depends(current_user)
):

    response.headers["Cache-Control"] = "no-store"

    return view_cart(user["user_id"])
