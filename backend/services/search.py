from backend.database.connection import retry_disconnect
from math import radians, sin, cos, asin, sqrt, ceil

from psycopg.rows import dict_row

from backend.database.connection import get_connection
from backend.schemas.search import SearchFilters, Match


# Average restaurant coordinates calculated from dataset v1
# Used only when customer coordinates are unavailable

CENTRES = {
    "bengaluru": (12.96801, 77.58710),
    "chennai": (13.06893, 80.27467),
    "delhi": (28.62248, 77.21457),
    "hyderabad": (17.38923, 78.48036),
    "mumbai": (19.05897, 72.87822),
    "pune": (18.51159, 73.87447),
}


# Map user diets to permitted dish classifications

KIND = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


# Delivery simulation configuration

DELIVERY_SPEED_KMPH = 25
EARTH_RADIUS_KM = 6371


# Calculate geographical distance using Haversine

def distance_km(lat1, lng1, lat2, lng2):

    a, b, c, d = map(
        radians,
        (lat1, lng1, lat2, lng2)
    )

    h = (
        sin((c - a) / 2) ** 2
        + cos(a) * cos(c) * sin((d - b) / 2) ** 2
    )

    return 2 * EARTH_RADIUS_KM * asin(
        sqrt(min(1, h))
    )


def travel_minutes(km):
    return ceil(km * 60 / DELIVERY_SPEED_KMPH)


def basket_eta(city, rows):
    # A cart belongs to one restaurant. Simulate concurrent preparation
    # and a single delivery to the saved city's reference point.
    origin = CENTRES[city.casefold()]
    km = distance_km(*origin, rows[0]["lat"], rows[0]["lng"])
    return max(item["prep_minutes"] for item in rows) + travel_minutes(km)


# Search restaurants and return eligible recommendations

@retry_disconnect(read_only=True)
def search_restaurants(f: SearchFilters) -> list[Match]:

    city = f.city.lower()

    # Reject unsupported cities
    if city not in CENTRES:
        return []

    # Determine customer location
    estimated = f.lat is None

    if estimated:
        origin = CENTRES[city]
    else:
        origin = (f.lat, f.lng)

    # Fetch initial candidates from PostgreSQL
    with get_connection() as conn:

        with conn.cursor(row_factory=dict_row) as cur:

            cur.execute("""
                SELECT
                    r.id AS restaurant_id,
                    r.name AS restaurant_name,
                    r.cuisine,
                    r.rating AS restaurant_rating,
                    r.lat,
                    r.lng,

                    d.id,
                    d.name,
                    d.veg_type,
                    d.jain_friendly,
                    d.spice_level,
                    d.allergens,
                    d.price,
                    d.prep_minutes,
                    d.rating

                FROM restaurants r

                JOIN dishes d
                    ON d.restaurant_id = r.id

                WHERE r.is_open
                    AND LOWER(r.city) = %s
                    AND r.rating >= %s
                    AND d.spice_level BETWEEN %s AND %s

            """, (
                city,
                f.min_rating,
                f.min_spice,
                f.max_spice
            ))

            rows = cur.fetchall()

    matches = []

    excluded_allergens = set(f.allergens)

    # Apply additional business constraints
    for row in rows:

        # Cuisine filtering
        if (
            f.cuisine
            and f.cuisine.lower() != row["cuisine"].lower()
        ):
            continue

        # Dish name filtering
        if (
            f.dish_name
            and f.dish_name.lower() not in row["name"].lower()
        ):
            continue

        # Dietary restrictions
        if row["veg_type"] not in KIND[f.diet]:
            continue

        # Additional Jain requirement
        if f.diet == "jain" and not row["jain_friendly"]:
            continue

        # Allergen exclusion
        if excluded_allergens.intersection(row["allergens"]):
            continue

        # Budget filtering
        if (
            f.max_price is not None
            and row["price"] > f.max_price
        ):
            continue

        # Calculate distance
        km = distance_km(
            *origin,
            row["lat"],
            row["lng"]
        )

        # Calculate total delivery time
        eta = row["prep_minutes"] + travel_minutes(km)

        # Reject dishes exceeding requested delivery time
        if f.max_eta is not None and eta > f.max_eta:
            continue

        # Create a validated recommendation
        matches.append(
            Match(
                restaurant_id=row["restaurant_id"],
                restaurant_name=row["restaurant_name"],
                cuisine=row["cuisine"],
                restaurant_rating=row["restaurant_rating"],
                dish=row,
                distance_km=round(km, 2),
                eta_minutes=eta,
                location_source=(
                    "city_estimate"
                    if estimated
                    else "coordinates"
                )
            )
        )

    # Apply the requested priority to all dishes before picking a restaurant's
    # representative. Sorting just the representatives can hide a faster dish.
    def priority(m):
        primary = {"price": m.dish.price, "eta": m.eta_minutes, "rating": -m.dish.rating}
        return (primary[f.sort_by], -m.dish.rating, m.eta_minutes, m.dish.price, m.dish.id)

    matches.sort(key=priority)

    # Return the highest-ranked dish per restaurant
    best = {}

    for match in matches:

        best.setdefault(
            match.restaurant_id,
            match
        )

    return list(best.values())
