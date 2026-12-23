from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parents[1]

# Read production credentials explicitly
url = dotenv_values(ROOT / ".env").get("DATABASE_URL")

host = urlsplit(url or "").hostname or ""

label, _, suffix = host.partition(".")

# Ensure we are targeting the intended Neon region
if not (
    label.endswith("-pooler")
    and host.endswith(".neon.tech")
    and "ap-southeast-1" in host.split(".")
):
    raise SystemExit("Unexpected Neon target. Stopping.")

# Derive the direct endpoint for schema migrations
direct = label.removesuffix("-pooler") + "." + suffix

try:

    print("Connecting to Neon Singapore...")

    with psycopg.connect(
        url,
        host=direct,
        connect_timeout=15
    ) as conn:

        conn.execute("SET LOCAL search_path TO public")

        conn.execute("SET LOCAL lock_timeout = '5s'")

        migrations = (
            "orders.sql",
            "placement.sql"
        )

        for name in migrations:

            path = ROOT / "backend/database" / name

            sql = path.read_text()

            conn.execute(sql, prepare=False)

            print("Applied:", name)

    print("Migration transaction committed.")

    # Verify through the application's pooled endpoint
    with psycopg.connect(
        url,
        connect_timeout=15
    ) as conn:

        conn.execute("SET TRANSACTION READ ONLY")

        conn.execute("""
            SELECT id, second_id, quote
            FROM public.order_confirmations
            LIMIT 0
        """)

        conn.execute("""
            SELECT id, confirmation_id, status, quote
            FROM public.orders
            LIMIT 0
        """)

        conn.execute("""
            SELECT last_edit_id
            FROM public.carts
            LIMIT 0
        """)

        counts = conn.execute("""
            SELECT
                (SELECT COUNT(*) FROM public.restaurants),
                (SELECT COUNT(*) FROM public.dishes)
        """).fetchone()

        if counts != (120, 3000):
            raise SystemExit(
                "Unexpected catalogue totals. Stop before deploying."
            )

        print()
        print("========== PRODUCTION DATABASE ==========")
        print("Order confirmations: VERIFIED")
        print("Orders: VERIFIED")
        print("Cart recovery column: VERIFIED")
        print("Restaurants:", counts[0])
        print("Dishes:", counts[1])
        print()
        print("NEON MIGRATION SUCCESSFUL")

except psycopg.Error as exc:

    raise SystemExit(
        f"Database check failed: {type(exc).__name__}, "
        f"SQLSTATE {exc.sqlstate}"
    )
