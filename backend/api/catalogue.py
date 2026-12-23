from fastapi import APIRouter, HTTPException

from backend.services.catalogue import get_menu
from backend.schemas.catalogue import Menu


# Group all restaurant endpoints
router = APIRouter(
    prefix="/api/restaurants",
    tags=["Catalogue"]
)


# Retrieve the menu of a specific restaurant
@router.get("/{restaurant_id}/menu")
def read_menu(restaurant_id: str) -> Menu:

    menu = get_menu(restaurant_id)

    # Return HTTP 404 for unknown restaurants
    if menu is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    return menu
