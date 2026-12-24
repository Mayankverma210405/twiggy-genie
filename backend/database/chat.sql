CREATE TABLE IF NOT EXISTS genie_chats (

    user_id UUID PRIMARY KEY
        REFERENCES users(id) ON DELETE CASCADE,

    version BIGINT NOT NULL DEFAULT 0,

    busy_until TIMESTAMPTZ,

    state JSONB NOT NULL DEFAULT '{}'::jsonb
);
