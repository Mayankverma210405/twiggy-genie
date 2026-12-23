from psycopg import OperationalError
from backend.database.connection import LostConnection
from backend.database.connection import retry_disconnect
import hashlib
import secrets

from psycopg.rows import dict_row

from backend.database.connection import get_connection


# Convert a bearer token into a lookup digest
def digest(token: str) -> str:

    return hashlib.sha256(
        token.encode()
    ).hexdigest()


# Generate a session for an existing user
def issue_session(cur, user_id):

    # Generate 32 random bytes
    token = secrets.token_urlsafe(32)

    # Store only the token digest
    cur.execute("""
        INSERT INTO sessions (
            token_hash,
            user_id,
            expires_at
        )
        VALUES (
            %s,
            %s,
            now() + interval '24 hours'
        )
    """, (digest(token), user_id))

    return token


# Create a fresh competition evaluation account
@retry_disconnect(read_only=False)
def create_eval_user(profile):

    try:
        with get_connection() as conn:

            with conn.cursor() as cur:

                # Create a new identity
                cur.execute("""
                    INSERT INTO users (is_eval)
                    VALUES (TRUE)
                    RETURNING id
                """)

                user_id = cur.fetchone()[0]

                # Store profile constraints
                cur.execute("""
                    INSERT INTO user_profiles (
                        user_id,
                        diet,
                        allergens,
                        city,
                        budget
                    )
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    user_id,
                    profile.diet,
                    profile.allergens,
                    profile.city,
                    profile.budget
                ))

                # Create the user's authenticated session
                token = issue_session(cur, user_id)
    except LostConnection as exc:

        # Existing retry logic handles pre-commit disconnects
        if not exc.during_commit:
            raise

        # PostgreSQL may have committed successfully.
        # Verify the original session without repeating inserts.
        try:
            saved = resolve_token(token)

        except OperationalError as error:

            # Prevent a failed verification from replaying a write
            raise OperationalError(
                "Session verification failed"
            ) from error

        # Only recover a session belonging to this exact user
        if saved is None or str(saved["user_id"]) != str(user_id):
            raise

    return token


# Resolve a token into its authenticated profile
@retry_disconnect(read_only=True)
def resolve_token(token: str):

    with get_connection() as conn:

        with conn.cursor(row_factory=dict_row) as cur:

            cur.execute("""
                SELECT
                    p.user_id,
                    p.diet,
                    p.allergens,
                    p.city,
                    p.budget, p.address

                FROM sessions s

                JOIN user_profiles p
                    ON p.user_id = s.user_id

                WHERE s.token_hash = %s
                    AND s.expires_at > now()

            """, (digest(token),))

            return cur.fetchone()
