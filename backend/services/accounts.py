import hashlib
import secrets

from threading import BoundedSemaphore

from backend.database.connection import get_connection
from backend.services.auth import issue_session


# Limit concurrent password hashing operations
# to control memory consumption

slots = BoundedSemaphore(2)


# Generate a password hash using scrypt

def hash_password(password, salt):

    with slots:

        return hashlib.scrypt(
            password.encode(),
            salt=salt,
            n=2**15,
            r=8,
            p=3,
            maxmem=64 * 1024 * 1024,
            dklen=32
        )


# Register a regular customer

def register(username, password, profile):

    # Generate a unique random salt
    salt = secrets.token_bytes(16)

    # Hash the password before opening the transaction
    hashed = hash_password(password, salt)

    with get_connection() as conn:

        with conn.cursor() as cur:

            # Create user identity
            cur.execute("""
                INSERT INTO users (is_eval)
                VALUES (FALSE)
                RETURNING id
            """)

            uid = cur.fetchone()[0]

            # Store credentials
            cur.execute("""
                INSERT INTO credentials (
                    user_id,
                    username,
                    salt,
                    password_hash
                )
                VALUES (%s, %s, %s, %s)
            """, (
                uid,
                username.lower(),
                salt,
                hashed
            ))

            # Store customer preferences
            cur.execute("""
                INSERT INTO user_profiles (
                    user_id,
                    diet,
                    allergens,
                    city,
                    budget,
                    address
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                uid,
                profile.diet,
                profile.allergens,
                profile.city,
                profile.budget,
                profile.address
            ))

            # Automatically issue a session
            return issue_session(cur, uid)


# Authenticate an existing customer

def login(username, password):

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute("""
                SELECT
                    user_id,
                    salt,
                    password_hash
                FROM credentials
                WHERE username = %s
            """, (username.lower(),))

            row = cur.fetchone()

    # Perform password hashing even for unknown usernames
    candidate = hash_password(
        password,
        row[1] if row else bytes(16)
    )

    # Verify the supplied password
    if not row or not secrets.compare_digest(
        candidate,
        row[2]
    ):
        return None

    # Issue a fresh session for the same user
    with get_connection() as conn:

        with conn.cursor() as cur:

            return issue_session(cur, row[0])
