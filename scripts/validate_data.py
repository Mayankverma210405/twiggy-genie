import json
from pathlib import Path
from zipfile import ZipFile
from collections import Counter

# Find the project root directory
ROOT = Path(__file__).resolve().parents[1]

# Location of the official dataset
DATA = ROOT / "data" / "raw" / "twiggy_genie_v1.zip"

# Open the ZIP and read JSON files directly
with ZipFile(DATA) as archive:

    restaurants = json.loads(
        archive.read("twiggy_genie_v1/restaurants.json")
    )

    dishes = json.loads(
        archive.read("twiggy_genie_v1/dishes.json")
    )

    intents = json.loads(
        archive.read("twiggy_genie_v1/intents.json")
    )

# Check dataset sizes
if len(restaurants) != 120:
    raise ValueError("Invalid restaurant count")

if len(dishes) != 3000:
    raise ValueError("Invalid dish count")

if len(intents) != 40:
    raise ValueError("Invalid intent count")

# Verify all original restaurant IDs
restaurant_ids = {r["id"] for r in restaurants}

expected_ids = {f"R{i:03d}" for i in range(1, 121)}

if restaurant_ids != expected_ids:
    raise ValueError("Invalid restaurant IDs")

# Verify all original dish IDs
dish_ids = {d["id"] for d in dishes}

expected_dishes = {f"D{i:04d}" for i in range(1, 3001)}

if dish_ids != expected_dishes:
    raise ValueError("Invalid dish IDs")

# Count dishes belonging to each restaurant
menu_sizes = Counter(d["restaurant_id"] for d in dishes)

if set(menu_sizes) != restaurant_ids:
    raise ValueError("Invalid restaurant reference")

if any(size != 25 for size in menu_sizes.values()):
    raise ValueError("Incorrect menu size")

# Validate dietary information
for dish in dishes:

    if dish["veg_type"] not in {"veg", "egg", "nonveg"}:
        raise ValueError("Invalid dietary classification")

    if not isinstance(dish["allergens"], list):
        raise ValueError("Invalid allergen information")

# Validate evaluation cases
for intent in intents:
    if not all(intent.get(k) for k in ("profile", "text", "expect")):
        raise ValueError("Incomplete evaluation case")

# Collect statistics
cities = {r["city"] for r in restaurants}

print("Dataset validation successful")
print("Restaurants:", len(restaurants))
print("Dishes:", len(dishes))
print("Cities:", len(cities))
print("Intents:", len(intents))
print("Dishes per restaurant: 25")
print("All checks passed!")
