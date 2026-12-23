from typing import Annotated

from fastapi import APIRouter, Query

from backend.schemas.search import SearchFilters, Match
from backend.services.search import search_restaurants


router = APIRouter(
    tags=["Catalogue"]
)


@router.get("/api/restaurants/search")
def search(
    filters: Annotated[SearchFilters, Query()]
) -> list[Match]:

    return search_restaurants(filters)
