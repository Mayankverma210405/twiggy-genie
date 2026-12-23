from backend.database.connection import ROOT, get_connection


def setup_accounts():

    schema = (
        ROOT / "backend/database/accounts.sql"
    ).read_text()

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute(schema)

    print("Credentials table ready")
    print("Carts table ready")
    print("Cart items table ready")


if __name__ == "__main__":
    setup_accounts()
