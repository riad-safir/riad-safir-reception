# MyRiad

Reception desk for Riad Safir Marrakech.
CSC 3326 team project under org `riad-safir`.

Repo: https://github.com/riad-safir/riad-safir-reception

Stack:
- PostgreSQL for schema, views, rules, and sample data
- FastAPI + Jinja pages
- Guest and host UI follow DESIGN.md
- Logo: app/static/img/logo.svg
- Stay totals stay in MAD. Cash can be MAD or EUR (Part 5 R8).

Two faces on one database:
- Guest site `/` to book a stay
- Host desk `/host` to manage stays, payments, and check in

Auth:
- Guests do not log in. The `guest` table is contact details on a booking.
- Host uses `/host` with a desk PIN set in `HOST_PIN` and the default is `safir`
- Set `MYRIAD_SECRET` to a long random string so logins and booking links survive a restart
- A guest booking page only opens from checkout or `/find` because its link carries a key

No Node.js app in this repo.

## Layout

```
sql/                  database scripts 01 to 04
app/main.py           app wiring
app/web.py            shared page helpers
app/guest.py          guest booking routes
app/host.py           host desk routes
app/db.py             postgres helpers
app/property.py       riad copy and photos
app/templates/guest/  guest pages and partials
app/templates/host/   host pages and partials
app/static/css/guest/ guest styles by section
app/static/css/host/  host styles by section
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

`make db` wipes local `myriad` data then reloads the SQL files.
Run it after you change anything under `sql/`.

## Useful SQL

```sql
SET search_path TO myriad;
SELECT * FROM rooms_available(business_today(), business_today() + 2);
SELECT * FROM reservation_financials;
SELECT * FROM expected_arrivals();
```

Booking rules live in SQL, not in the Python layer.
Team members should be able to explain the tables and those functions.

Confirmed and checked-in stays block rooms. When reception saves a pending
reservation, its rooms are held for 15 minutes (`hold_until`). Online checkout
checks room availability when the guest submits their booking. This records
the current choice for the pending-hold question in Part 5, Section F.

PostgreSQL checks availability, the 30% deposit, and the balance before check-in
for app and direct SQL writes. Rule-sensitive writes use one transaction lock
for the riad, so two staff sessions cannot confirm overlapping stays for the
same room. A room type needs a physical room and a rate that covers today and
its earlier booking dates. An agreed nightly rate stays fixed on its allocation.

For EUR cash, enter the MAD equivalent toward the stay and the euros received.
No live FX. Staff type both numbers.

To refresh rules on an existing team database, apply `sql/02_views.sql` then
`sql/04_rules.sql` with `psql -X -v ON_ERROR_STOP=1`. The rules script validates
existing records. If it reports an invalid record, reconcile that record before
retrying. Use `make db` for a fresh local sample database.
