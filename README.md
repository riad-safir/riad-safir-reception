# MyRiad

Reception desk for Riad Safir Marrakech
CSC 3326 team project under org `riad-safir`

Repo: https://github.com/riad-safir/riad-safir-reception

Stack:
- PostgreSQL for schema views rules and sample data
- FastAPI + Jinja for the reception pages
- Tailwind CDN for styling
- Money is MAD only

No Node.js app in this repo

## Layout

```
sql/                  database scripts 01 to 04
app/                  FastAPI + Jinja templates
scripts/install_db.sh rebuild the database
Makefile              short team commands
requirements.txt      python packages
```

## Short commands

From this folder:

```bash
make install-deps   # once create venv and install python packages
make db             # rebuild postgres from sql/01 to sql/04
make run            # start app at http://127.0.0.1:8000
make stop           # free port 8000
make restart        # stop then run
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
Team members should be able to explain the tables and those functions
