-- Store the second approval challenge for high-value orders
ALTER TABLE order_confirmations
    ADD COLUMN IF NOT EXISTS second_id UUID;

-- Allow ownership to be enforced through a composite foreign key
CREATE UNIQUE INDEX IF NOT EXISTS confirmation_owner
ON order_confirmations (id, user_id);

-- Permanent customer orders
CREATE TABLE IF NOT EXISTS orders (

    id UUID PRIMARY KEY,

    user_id UUID NOT NULL,

    confirmation_id UUID NOT NULL UNIQUE,

    quote JSONB NOT NULL,

    placed_at TIMESTAMPTZ NOT NULL
        DEFAULT clock_timestamp(),

    status TEXT NOT NULL DEFAULT 'PLACED'
        CHECK (
            status IN (
                'PLACED',
                'ACCEPTED',
                'PREPARING',
                'OUT_FOR_DELIVERY',
                'DELIVERED',
                'CANCELLED'
            )
        ),

    FOREIGN KEY (confirmation_id, user_id)
        REFERENCES order_confirmations(id, user_id)
);

-- Efficient customer order history lookup
CREATE INDEX IF NOT EXISTS orders_by_user
ON orders (user_id, placed_at DESC);
