"""Private lookups. No caller-supplied identity, tokens, addresses or raw history."""
from functools import lru_cache

from backend.database.connection import get_connection, retry_disconnect


@lru_cache(maxsize=1)
@retry_disconnect(read_only=True)
def menu_terms():
    # Public catalogue vocabulary only. Prices, availability and eligibility are
    # always checked live via MCP. A process restart refreshes this small index.
    with get_connection() as conn:
        rows = conn.execute("SELECT DISTINCT lower(name) FROM dishes")
        return frozenset(term for (name,) in rows for term in (name, name.partition(" (")[0]))


@retry_disconnect(read_only=True)
def usual_dish(uid):
    # Only delivered orders. Unpolled orders become delivered after 90s in
    # the simulator. Count separate orders, not servings. Require a repeat.
    with get_connection() as conn:
        match = conn.execute("""
            WITH recent AS (
                SELECT id, placed_at, quote FROM orders
                WHERE user_id = %s AND status <> 'CANCELLED'
                  AND (status = 'DELIVERED' OR placed_at <= now() - interval '90 seconds')
                ORDER BY placed_at DESC LIMIT 20
            )
            SELECT split_part(d.name, ' (', 1) AS dish
            FROM recent o
            CROSS JOIN LATERAL jsonb_array_elements(o.quote->'items') AS item
            JOIN dishes d ON d.id = (item->>'dish_id')
            GROUP BY 1 HAVING count(DISTINCT o.id) >= 2
            ORDER BY count(DISTINCT o.id) DESC, max(o.placed_at) DESC, 1
            LIMIT 1
        """, (uid,)).fetchone()
    return match[0] if match else None
