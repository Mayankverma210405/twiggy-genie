from backend.database.connection import ROOT, get_connection


def setup_auth():

    schema = (
        ROOT / "backend/database/auth.sql"
    ).read_text()

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute(schema)

    print("Authentication tables created successfully!")


if __name__ == "__main__":
    setup_auth()
