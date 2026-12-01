# MyRiad

Reception desk for Riad Safir Marrakech
CSC 3326 team project under org `riad-safir`

Repo: https://github.com/riad-safir/riad-safir-reception

Stack:
- PostgreSQL for schema views rules and sample data
- FastAPI + Jinja pages
- Tailwind CDN + DaisyUI
- Balances are in MAD. Cash can be recorded in MAD or EUR.

Two faces on one database:
- Guest site `/` book a stay like a small booking portal
- Host desk `/host` manage stays payments check in

No Node.js app in this repo

## Layout

```
sql/                  database scripts 01 to 04
app/templates/guest/  customer booking pages
app/templates/host/   reception desk pages
scripts/install_db.sh rebuild the database
Makefile              short team commands
requirements.txt      python packages
```

## Short commands

From this folder:

```bash
make install-deps   # once create venv and install python packages
make db             # rebuild postgres from sql/01 to sql/04
make run            # start app
                    # guest http://127.0.0.1:8000
                    # host  http://127.0.0.1:8000/host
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

Pending bookings leave rooms available until confirmation. PostgreSQL checks
availability and the 30% deposit on confirmation and requires the balance to
be settled before check-in. Each room type must have a room and a rate by commit.

For EUR cash, enter the MAD equivalent in **Amount MAD** and the cash received
in **Original amount (EUR cash only)**. The receipt shows both amounts.

To apply these changes to an existing team database, apply `sql/02_views.sql`
and `sql/04_rules.sql` in that order with `psql -X -v ON_ERROR_STOP=1`. The
scripts preserve bookings and receipts. Use `make db` to load fresh sample data
into a disposable database.
