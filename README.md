# MyRiad

Reception database for Riad Safir Marrakech.

CSC 3326 team project. GitHub org: riad-safir

Repo: https://github.com/riad-safir/myriad

The important part is the PostgreSQL schema. There is also a small Node server and a plain HTML page so you can demo bookings.

## What you need

PostgreSQL 14 or newer

Node.js 20 or newer

psql

DBeaver or pgAdmin if you want a GUI

## Install PostgreSQL

```bash
sudo apt update
sudo apt install postgresql postgresql-contrib
sudo systemctl enable --now postgresql
```

Check port 5432:

```bash
sudo systemctl status postgresql
```

## Create the database

```bash
psql -d postgres -c "CREATE DATABASE myriad OWNER hajji;"
```

Change hajji if your Linux user name is different.

## Load the SQL

From the project folder:

```bash
cd /home/hajji/Desktop/Database_Project/myriad

psql -X -v ON_ERROR_STOP=1 -d myriad -f sql/01_schema.sql
psql -X -v ON_ERROR_STOP=1 -d myriad -f sql/02_views.sql
psql -X -v ON_ERROR_STOP=1 -d myriad -f sql/03_seed.sql
psql -X -v ON_ERROR_STOP=1 -d myriad -f sql/04_rules.sql
```

Or one shot:

```bash
npm run db:reset
```

## Run the app

```bash
npm install
npm start
```

Open http://127.0.0.1:3000

## DBeaver

Host 127.0.0.1

Port 5432

Database myriad

User hajji

Password empty for local use if your install allows it

Then open schema myriad.

Useful queries:

```sql
SET search_path TO myriad;
SELECT * FROM room;
SELECT * FROM rooms_available(business_today(), business_today() + 2);
SELECT * FROM expected_arrivals();
SELECT * FROM reservation_financials;
```

## Folder layout

```
myriad/
  README.md
  package.json
  server.js
  public/               reception UI
  sql/
    01_schema.sql       tables and keys
    02_views.sql        availability and balances
    03_seed.sql         demo rows
    04_rules.sql        confirm check in helpers
```

Course PDFs and notes live outside this repo in `../course-docs/`.


## What the demo can do

Search rooms free for a whole stay

List reservations and balances

Add a payment

Confirm check in check out using database rules

Create a guest and a pending booking

## Reset

```bash
npm run db:reset
```

## Team

Invite members in the riad-safir org.

Push to this repo. Be ready to explain the tables and the SQL functions.
