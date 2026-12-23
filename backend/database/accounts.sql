-- ==========================================
-- REGULAR USER CREDENTIALS
-- ==========================================

CREATE TABLE IF NOT EXISTS credentials (

    user_id UUID PRIMARY KEY
        REFERENCES users(id)
        ON DELETE CASCADE,

    username TEXT UNIQUE NOT NULL
        CHECK (username = lower(username)),

    salt BYTEA NOT NULL,

    password_hash BYTEA NOT NULL
);


-- ==========================================
-- SHOPPING CARTS
-- ==========================================

CREATE TABLE IF NOT EXISTS carts (

    user_id UUID PRIMARY KEY
        REFERENCES users(id)
        ON DELETE CASCADE,

    version BIGINT NOT NULL DEFAULT 0
        CHECK (version >= 0)
);


-- ==========================================
-- INDIVIDUAL CART ITEMS
-- ==========================================

CREATE TABLE IF NOT EXISTS cart_items (

    user_id UUID
        REFERENCES carts(user_id)
        ON DELETE CASCADE,

    dish_id TEXT REFERENCES dishes(id),

    quantity INTEGER NOT NULL
        CHECK (quantity > 0),

    PRIMARY KEY (user_id, dish_id)
);

ALTER TABLE public.carts
ADD COLUMN IF NOT EXISTS last_edit_id UUID;
