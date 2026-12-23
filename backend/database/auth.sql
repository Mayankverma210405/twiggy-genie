-- ====================================
-- USERS
-- ====================================

CREATE TABLE IF NOT EXISTS users (

    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    is_eval BOOLEAN NOT NULL DEFAULT FALSE,

    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);


-- ====================================
-- USER PROFILES
-- ====================================

CREATE TABLE IF NOT EXISTS user_profiles (

    user_id UUID PRIMARY KEY
        REFERENCES users(id)
        ON DELETE CASCADE,

    diet TEXT NOT NULL
        CHECK (
            diet IN (
                'veg',
                'jain',
                'eggetarian',
                'nonveg'
            )
        ),

    allergens TEXT[] NOT NULL,

    city TEXT NOT NULL,

    address TEXT,

    budget INTEGER NOT NULL
        CHECK (budget >= 0)
);


-- ====================================
-- AUTHENTICATION SESSIONS
-- ====================================

CREATE TABLE IF NOT EXISTS sessions (

    token_hash TEXT PRIMARY KEY,

    user_id UUID NOT NULL
        REFERENCES users(id)
        ON DELETE CASCADE,

    expires_at TIMESTAMPTZ NOT NULL
);


CREATE INDEX IF NOT EXISTS sessions_user_idx
ON sessions(user_id);
