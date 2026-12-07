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

## Signing in

- Guests do not log in. The `guest` table is contact details on a booking.
- **Reception desk.** Once the app is running, open the [reception desk](http://127.0.0.1:8000/host).
  Type **`safir`** in the **Desk code** box, then click **Enter desk**.
- To use a different reception code, set `HOST_PIN` before starting the app.
- Set `MYRIAD_SECRET` to a long random string so logins and booking links survive a restart
- A guest booking page only opens from checkout or `/find` because its link carries a key

No Node.js app in this repo.

## Layout

```
myriad.sql            standalone PostgreSQL submission with sample data
Schema_Report.pdf     one-page dependencies and normalization report
sql/                  editable SQL sources in install order
tests/db_requirements.sql  PostgreSQL checks for the sample database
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
make db             # rebuild the local database from myriad.sql
make schema         # regenerate myriad.sql after editing sql/
make run            # start app
                    # guest http://127.0.0.1:8000
                    # host  http://127.0.0.1:8000/host
make stop           # free port 8000
make restart        # stop then run
```

`make db` wipes the local `myriad` database. After editing `sql/`, regenerate
`myriad.sql` with `make schema` before rebuilding. In pgAdmin, open `myriad.sql`
in the Query Tool for a fresh database and execute the whole file.

To verify the installation on the sample database, run
`psql -X -v ON_ERROR_STOP=1 -d myriad -f tests/db_requirements.sql`. The checks
run in a transaction and roll back the sample changes.

## Run the application with pgAdmin on Windows

1. Create a fresh `myriad` database in pgAdmin. Open `myriad.sql` for that
   database in the Query Tool and execute the whole file.
2. From the repository folder, install the Python dependencies and set the
   connection details for the PostgreSQL user that owns the database. In
   PowerShell, fill in the password when prompted.

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   $env:PGHOST = '127.0.0.1'
   $env:PGPORT = '5432'
   $env:PGDATABASE = 'myriad'
   $env:PGUSER = 'postgres'
   $env:PGPASSWORD = Read-Host 'PostgreSQL password' -MaskInput
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

3. Open the [guest site](http://127.0.0.1:8000/) to search and book rooms.
   To try the [reception desk](http://127.0.0.1:8000/host), type **`safir`**
   in the **Desk code** box and click **Enter desk**.

## Demonstrate the sample data

- Search from today to two days from today. Confirmed rooms 101 and 102 are
  excluded for the whole stay. Searching from their checkout date makes them
  available again. Room 301 has a pending hold for 15 minutes after seeding.
- In **Expected arrivals**, today's confirmed reservation has rooms 101 and
  102 and a 1,980 MAD outstanding balance. Reception can record that balance
  before checking in the guest.
- Open reservation 3 to see a paid, checked-out stay with bank transfer and
  cash payments. Its EUR receipt records 47 EUR as 500 MAD toward the stay.

## Useful SQL

```sql
SET search_path TO myriad;
SELECT * FROM rooms_available(business_today(), business_today() + 2);
SELECT * FROM reservation_financials;
SELECT * FROM expected_arrivals();
```

Booking rules live in SQL, not in the Python layer.
Team members should be able to explain the tables and those functions.

Confirmed and checked-in stays block rooms. Part 5 provisionally treated
pending requests as non-blocking. The team's current implementation gives
pending reservations saved through reception a 15-minute hold. A pending
request entered without a hold does not block a room. Set `hold_until` when
inserting a reservation. It can be shortened or cleared. Online checkout
checks availability when the guest submits the booking.

PostgreSQL checks availability, the 30% deposit, and the balance before check-in
for app and direct SQL writes. Rule-sensitive writes use one transaction lock
for the riad, so two staff sessions cannot confirm overlapping stays for the
same room. A room type needs a physical room and a rate that covers today and
its earlier booking dates. Restoring a room requires rate coverage on the
original booking date and preserves its agreed nightly rate. After check-out,
PostgreSQL retains the reservation, its stay dates and its allocated rooms.
Received payments can be dated today or earlier.
Guest email and phone are optional. When supplied, use an email address and a
phone number with `+`, the country code, and digits only.

For EUR cash, enter the MAD equivalent toward the stay and the euros received.
No live FX. Staff type both numbers.

To refresh rules on an existing team database, apply `sql/02_views.sql` then
`sql/04_rules.sql` with `psql -X -v ON_ERROR_STOP=1`. The rules script validates
existing records. If it reports an invalid record, reconcile that record before
retrying. Use `myriad.sql` for a fresh local sample database.

## AI use

The Part 5 submission records Claude and OpenAI Codex use during design.
For this revision, the team used OpenAI Codex to implement and test PostgreSQL
constraints, revise the sample data, and prepare the SQL file and schema report.
