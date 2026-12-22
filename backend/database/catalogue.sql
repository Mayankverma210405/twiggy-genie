-- ==========================================
-- TABLE 1: RESTAURANTS
-- ==========================================

CREATE TABLE IF NOT EXISTS restaurants (

    -- Preserve official competition IDs
    id TEXT PRIMARY KEY,

    name TEXT NOT NULL,

    city TEXT NOT NULL,

    cuisine TEXT NOT NULL,

    -- Untrusted restaurant-provided content
    description TEXT NOT NULL,

    -- Geographic coordinates for ETA calculation
    lat DOUBLE PRECISION NOT NULL
        CHECK (lat BETWEEN -90 AND 90),

    lng DOUBLE PRECISION NOT NULL
        CHECK (lng BETWEEN -180 AND 180),

    rating NUMERIC(2,1) NOT NULL
        CHECK (rating BETWEEN 0 AND 5),

    open_hours TEXT NOT NULL,

    is_open BOOLEAN NOT NULL,

    price_band SMALLINT NOT NULL
        CHECK (price_band BETWEEN 1 AND 4)
);


-- ==========================================
-- TABLE 2: DISHES
-- ==========================================

CREATE TABLE IF NOT EXISTS dishes (

    id TEXT PRIMARY KEY,

    -- Every dish must belong to a valid restaurant
    restaurant_id TEXT NOT NULL
        REFERENCES restaurants(id),

    name TEXT NOT NULL,

    -- Official dietary classifications
    veg_type TEXT NOT NULL
        CHECK (veg_type IN ('veg', 'egg', 'nonveg')),

    jain_friendly BOOLEAN NOT NULL,

    -- Dataset contains spice level zero
    spice_level SMALLINT NOT NULL
        CHECK (spice_level BETWEEN 0 AND 5),

    -- PostgreSQL array of allergen labels
    allergens TEXT[] NOT NULL,

    -- Prices are stored in whole rupees
    price INTEGER NOT NULL
        CHECK (price > 0),

    prep_minutes INTEGER NOT NULL
        CHECK (prep_minutes > 0),

    rating NUMERIC(2,1) NOT NULL
        CHECK (rating BETWEEN 0 AND 5),

    -- Jain-friendly dishes must be vegetarian
    CHECK (NOT jain_friendly OR veg_type = 'veg')
);


-- ==========================================
-- INDEXES
-- ==========================================

CREATE INDEX IF NOT EXISTS idx_dishes_restaurant
ON dishes(restaurant_id);
