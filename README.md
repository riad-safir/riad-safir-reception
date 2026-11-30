# MyRiad

Reception desk for Riad Safir Marrakech
CSC 3326 · org `riad-safir`

Postgres holds the schema and booking rules
FastAPI + Jinja serve the pages
Tailwind CDN for styling
Money is MAD only

## Layout

```
sql/                 database install scripts
app/                 FastAPI + Jinja templates
scripts/install_db.sh rebuild the database
requirements.txt     python deps
```

## Short commands

From the project folder:

```bash
make install-deps   # once create venv and install python packages
make db             # rebuild postgres from sql/01 to sql/04
make run            # start the app on http://127.0.0.1:8000
make stop           # stop whatever is on port 8000
make restart        # stop then start again
```

`make db` wipes local `myriad` data then reloads the SQL files
Run it after you change anything under `sql/`

## Useful SQL

```sql
SET search_path TO myriad;
SELECT * FROM rooms_available(business_today(), business_today() + 2);
SELECT * FROM reservation_financials;
SELECT * FROM expected_arrivals();
```

Booking rules live in SQL not in the python layer
