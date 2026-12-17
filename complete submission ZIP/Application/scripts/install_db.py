"""Install the two submission scripts into the dedicated database in PG* variables."""
import os
from pathlib import Path
import psycopg
root = Path(__file__).resolve().parents[1]
with psycopg.connect(os.environ.get("DATABASE_URL", ""), autocommit=True) as conn:
    for name in ("schema.sql", "data.sql"):
        with conn.cursor() as cur:
            cur.execute((root/name).read_text(encoding="utf-8"), prepare=False)
            while True:
                if cur.description:
                    for row in cur.fetchall(): print(*row, sep=" | ")
                if not cur.nextset(): break
        print(name + ": completed")
