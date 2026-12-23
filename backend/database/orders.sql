-- Store server-generated checkout confirmations
CREATE TABLE IF NOT EXISTS order_confirmations (

    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    user_id UUID NOT NULL
        REFERENCES users(id) ON DELETE CASCADE,

    cart_version BIGINT NOT NULL
        CHECK (cart_version >= 0),

    quote JSONB NOT NULL,

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT now(),

    expires_at TIMESTAMPTZ NOT NULL
        DEFAULT (now() + interval '5 minutes'),

    CHECK (expires_at > created_at)
);

-- Efficient lookup of customer confirmations
CREATE INDEX IF NOT EXISTS confirmations_user_idx
ON order_confirmations (user_id, expires_at);
