import json

from fastapi import HTTPException

from backend.database.connection import get_connection


def recovery_state(state):
    # A disconnected turn must not restore consent or erase earlier restrictions.
    return {k: state[k] for k in ("browse", "limit", "unverified") if k in state}


# Load or reserve a conversation turn
def load(uid, expected=None):

    with get_connection() as conn, conn.cursor() as cur:

        # Create the conversation on the first message
        if expected is not None:

            cur.execute("""
                INSERT INTO genie_chats (user_id)
                VALUES (%s)

                ON CONFLICT (user_id) DO NOTHING
            """, (uid,))

        # Lock this customer's conversation
        cur.execute("""
            SELECT
                version,
                busy_until > now(),
                state::text

            FROM genie_chats

            WHERE user_id = %s

            FOR UPDATE
        """, (uid,))

        version, busy, raw = cur.fetchone() or (
            0, False, "{}"
        )

        # Another message is still processing
        if busy:
            raise HTTPException(409, "CHAT_BUSY")

        if expected is not None:

            # Reject stale or duplicate requests
            if expected != version:
                raise HTTPException(409, "STALE_CHAT")

            version += 1

            # Reserve this turn before executing tools
            cur.execute("""
                UPDATE genie_chats

                SET version = %s,
                    state = %s::jsonb,
                    busy_until = now() + interval '90 seconds'

                WHERE user_id = %s
            """, (version, json.dumps(recovery_state(json.loads(raw))), uid))

        return version, json.loads(raw)


# Save the completed conversation turn
def save(uid, version, state):

    with get_connection() as conn, conn.cursor() as cur:

        cur.execute("""
            UPDATE genie_chats

            SET state = %s::jsonb,
                busy_until = NULL

            WHERE user_id = %s
              AND version = %s

            RETURNING version
        """, (
            json.dumps(state),
            uid,
            version
        ))

        # Prevent an older request overwriting newer state
        if not cur.fetchone():
            raise HTTPException(409, "STALE_CHAT")
