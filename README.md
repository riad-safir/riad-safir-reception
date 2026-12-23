# MyRiad, the Riad Safir reservation app

CSC 3326 Project Part 6. Soulaymane Alahiane 158002, Jihad El Hajji Anouar 158753, Hafsa El Mahfoudy 158085.

Two sites in one app. Guests search free rooms, book and pay a 30% deposit by card. Reception logs in with a desk code and runs the day: arrivals, payments, check in and check out, new bookings and a room type report. All business rules live in PostgreSQL (`schema.sql`). The app only reads and writes rows, so when a rule is broken the database refuses the row and the page shows its message.

## Install and run

You need PostgreSQL 14 or later and Python 3.11 or later.

1. Create an empty database called `myriad` (pgAdmin: right click Databases, Create, Database).
2. Open the Query Tool on it and run `schema.sql`, then `data.sql` (F5 each time). `data.sql` ends with a row count of every table.
3. In this folder, install the Python packages:
   ```
   python -m venv .venv
   .venv\Scripts\activate            (Windows)
   source .venv/bin/activate         (macOS, Linux)
   pip install -r requirements.txt
   ```
4. Tell the app how to reach the database, then start it:
   ```
   Windows PowerShell:
   $env:DATABASE_URL="postgresql://postgres:PASSWORD@localhost:5432/myriad"
   macOS, Linux:
   export DATABASE_URL=postgresql://postgres:PASSWORD@localhost:5432/myriad
   uvicorn app.main:app --port 8000
   ```
5. Guest site: http://127.0.0.1:8000. Reception: http://127.0.0.1:8000/host, desk code `safir`.

Settings, all optional except the database: `DATABASE_URL` (or the usual `PG*` variables), `MYRIAD_SECRET` (keeps desk logins and booking links valid across restarts), `HOST_PIN` (desk code, default `safir`), `MYRIAD_HTTPS=1` (secure cookie behind https), `MYRIAD_POOL_SIZE` (default 10). `GET /health` answers `{"status": "ok"}` when the app can reach PostgreSQL.

Tests: `pip install -r requirements-dev.txt`, then `pytest` in this folder. Each test file makes its own throwaway database from `schema.sql` and `data.sql` and drops it after, so the user you connect with needs CREATEDB. The suite covers every rule broken on purpose (62 must be refused, each for its own named reason, and 6 legal cases must pass), two desks racing for one room, and the app driven end to end with junk input. `queries/` has the four report queries for pgAdmin. `tools/make_data.py` rebuilds `data.sql` byte for byte. `screenshots/` and the one-page `README_onepage.pdf` show every screen, taken in order on one database.

## Screens and the tables they use

| # | Screen | What it does | Tables |
|---|---------------|---------------------------|-------------------------|
| 1 | Guest home `/` | Lists room types with tonight's price | room_type, room_rate |
| 2 | Free rooms `/rooms` | Rooms free for every night of the stay (Part 5 question 1) | room, room_type, room_rate, room_reservation, reservation |
| 3 | Checkout `/checkout` | **Adds** a guest (or finds a returning one by ID number), a booking, its rooms and a card deposit, then confirms it, in one transaction. Demo card: only the last 4 digits are kept | guest, reservation, room_reservation, payment, card_payment |
| 4 | Booking page `/booking/{id}` | Shows the stay, rooms, payments and balance | reservation, guest, room_reservation, room, payment and its subtypes, view reservation_balance |
| 5 | Find booking `/find` | Opens a booking from number, email and last name | reservation, guest |
| 6 | Desk login `/host/login` | Signed cookie, no table | none |
| 7 | Today `/host` | Arrivals, rooms free tonight, open stays | reservation, guest, room_reservation, room, view reservation_balance |
| 8 | Arrivals `/host/arrivals` | Confirmed guests arriving today (Part 5 question 3) | reservation, guest, room_reservation, room, view reservation_balance |
| 9 | Bookings `/host/reservations` | **Lists** bookings by status with charge, paid and balance (Part 5 question 2) | reservation, guest, view reservation_balance |
| 10, 11, 12 | Booking detail `/host/reservations/{id}` | **Adds** a payment with its card, cash or transfer row. **Changes** the status. Screen 11 shows check in refused while money is owed | reservation, guest, room_reservation, room, room_type, payment, card_payment, cash_payment, transfer_payment, view reservation_balance |
| 13 | Free rooms `/host/availability` | Same search as screen 2, with a Book link | as screen 2 |
| 14, 15, 17 | New booking `/host/new` | **Adds** a guest, then a pending booking and its rooms | guest, reservation, room_reservation, room, room_type |
| 16 | Rejected insert | Check out before check in. PostgreSQL refuses it with `reservation_stay_dates` | reservation |
| 18 | Report `/host/report` | The hard query: nights sold, occupancy and revenue per room type | reservation, room_reservation, room, room_type |

## AI use

We used Claude (Anthropic) to help with the code and to refine the wording of our text. All results and design decisions are our own.

Database writes that affect booking rules serialize on a single internal PostgreSQL row, following PR #7. A stale repeatable-read writer receives a serialization error and must retry the entire transaction. This trades write concurrency for consistency at a single riad. The added tests cover overlapping writers, receipt retries, payment precision and incomplete bookings.
