# runs the real app on a fresh copy of the database
# every page opens and junk input never gives a 500
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(fresh_db, monkeypatch_module):
    monkeypatch_module.setenv("DATABASE_URL", fresh_db)
    from app import db
    from app.main import app
    db.close()  # forget any pool left over from another module
    with TestClient(app) as c:
        yield c
    db.close()


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


@pytest.fixture(scope="module")
def desk(client):
    r = client.post("/host/login", data={"pin": "safir"}, follow_redirects=False)
    assert r.status_code == 303
    return client


@pytest.fixture(scope="module")
def day(client):
    from app.web import today
    return today()


def d(day, n):
    return str(day + timedelta(days=n))


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize("path", ["/", "/find"])
def test_guest_pages_open(client, path):
    assert client.get(path).status_code == 200


def test_free_rooms_search(client, day):
    r = client.get(f"/rooms?check_in={d(day, 0)}&check_out={d(day, 2)}")
    assert r.status_code == 200
    assert "201" in r.text and "202" in r.text


def test_desk_needs_login(client):
    fresh = TestClient(client.app)
    r = fresh.get("/host", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("/host/login")


def test_wrong_desk_code(client):
    r = TestClient(client.app).post("/host/login", data={"pin": "nope"})
    assert "Wrong desk code" in r.text


@pytest.mark.parametrize("path", [
    "/host", "/host/arrivals", "/host/reservations", "/host/reservations?status=all",
    "/host/reservations?status=cancelled", "/host/reservations/158", "/host/availability",
    "/host/new", "/host/report", "/host/report?start=2026-07-01&end=2026-08-01",
])
def test_desk_pages_open(desk, path):
    assert desk.get(path).status_code == 200


def test_arrivals_show_part5_question3(desk):
    r = desk.get("/host/arrivals")
    assert "Amine Bennani" in r.text


def test_guest_books_and_pays_deposit(client, day):
    form = {
        "check_in": d(day, 30), "check_out": d(day, 32), "room_ids": "7", "guest_counts": "2",
        "amount_mad": "456", "first_name": "Sara", "last_name": "Idrissi", "email": "sara.idrissi@gmail.com",
        "phone_country": "+212", "phone_local": "0612345678", "id_doc_number": "BE 123456",
        "card_brand": "Visa", "card_number": "4242 4242 4242 4242",
    }
    r = client.post("/checkout", data=form, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/booking/")
    page = client.get(r.headers["location"])
    assert "Sara" in page.text and "confirmed" in page.text.lower()


def test_guest_deposit_too_small(client, day):
    form = {"check_in": d(day, 40), "check_out": d(day, 42), "room_ids": "7", "guest_counts": "1",
            "amount_mad": "10", "first_name": "Sara", "last_name": "Idrissi", "email": "s@gmail.com",
            "phone_local": "612345678", "card_brand": "Visa", "card_number": "4242 4242 4242 4242"}
    assert "The deposit is at least" in client.post("/checkout", data=form).text


def test_booking_link_needs_its_token(client):
    r = client.get("/booking/1?k=wrong", follow_redirects=False)
    assert r.headers["location"].endswith("/find")


def test_check_in_refused_while_money_is_owed(desk):
    r = desk.post("/host/reservations/158/status", data={"status": "checked-in"}, follow_redirects=False)
    assert "still%20owes" in r.headers["location"]


def test_pay_balance_then_check_in(desk):
    r = desk.post("/host/reservations/158/payments", data={
        "amount_mad": "2128", "payment_method": "CASH", "currency_code": "MAD", "receipt_no": "R-PYTEST-1"},
        follow_redirects=False)
    assert r.headers["location"].endswith("saved=payment")
    r = desk.post("/host/reservations/158/status", data={"status": "checked-in"}, follow_redirects=False)
    assert r.headers["location"].endswith("saved=status")


def test_rejected_insert_shows_the_constraint(desk, day):
    # the Part G screenshot with check-out before check-in
    r = desk.post("/host/new", data={"guest_id": "1", "check_in_date": d(day, 7), "check_out_date": d(day, 5),
                                     "channel": "Phone", "room_ids": "5", "guest_counts": "1"})
    assert "reservation_stay_dates" in r.text


def test_desk_adds_guest_then_booking(desk, day):
    r = desk.post("/host/guests", data={"first_name": "Nadia", "last_name": "Tazi", "city": "Fes",
                                        "nationality": "Moroccan"}, follow_redirects=False)
    assert "new_guest=" in r.headers["location"]
    guest_id = r.headers["location"].split("new_guest=")[1]
    r = desk.post("/host/new", data={"guest_id": guest_id, "check_in_date": d(day, 50),
                                     "check_out_date": d(day, 52), "channel": "Phone",
                                     "room_ids": "5", "guest_counts": "2"}, follow_redirects=False)
    assert r.headers["location"].endswith("saved=booking")


@pytest.mark.parametrize("amount", ["NaN", "Infinity", "abc", ""])
def test_junk_amounts_never_saved(desk, amount):
    r = desk.post("/host/reservations/159/payments", data={
        "amount_mad": amount, "payment_method": "CASH", "receipt_no": "R-JUNK"}, follow_redirects=False)
    assert "error=" in r.headers["location"]


@pytest.mark.parametrize("path", [
    "/rooms?check_in=abc&check_out=2026-01-01", "/rooms", "/rooms?check_in=2020-01-01&check_out=2020-01-03",
    "/checkout?check_in=x&check_out=y&room_id=3", "/booking/99999999999?k=x", "/rooms?guests=abc",
    "/booking/abc", "/no/such/page",
])
def test_guest_junk_input(client, path):
    r = client.get(path, follow_redirects=False)
    assert r.status_code in (200, 303, 404)
    assert "json" not in r.headers.get("content-type", "")


@pytest.mark.parametrize("path", [
    "/host/availability?check_in=bad&check_out=2026-01-01", "/host/report?start=bad",
    "/host/reservations/99999999999", "/host/reservations?status=zzz",
])
def test_desk_junk_input(desk, path):
    r = desk.get(path)
    assert r.status_code in (200, 303)
    assert "isoformat" not in r.text and "invalid input syntax" not in r.text


@pytest.mark.parametrize("data", [
    {"check_in": "zz", "check_out": "yy", "room_ids": "3"},
    {"check_in": "2030-01-01", "check_out": "2030-01-03", "room_ids": "abc"},
])
def test_checkout_junk_post(client, data):
    assert client.post("/checkout", data=data, follow_redirects=False).status_code in (200, 303)


@pytest.mark.parametrize("data", [
    {"guest_id": "1", "check_in_date": "2030-01-01", "check_out_date": "2030-01-03", "room_ids": "zz", "guest_counts": "1"},
    {"guest_id": "x", "check_in_date": "zz", "check_out_date": "2030-01-03", "room_ids": "5", "guest_counts": "x"},
])
def test_new_booking_junk_post(desk, data):
    assert desk.post("/host/new", data=data, follow_redirects=False).status_code in (200, 303)


def checkout_form(day, **extra):
    form = {"check_in": d(day, 70), "check_out": d(day, 72), "room_ids": "8", "guest_counts": "1",
            "amount_mad": "999", "first_name": "Omar", "last_name": "Alaoui", "email": "omar.alaoui@gmail.com",
            "phone_country": "+212", "phone_local": "661234567", "card_brand": "Visa",
            "card_number": "4242424242424242"}
    form.update(extra)
    return form


def test_deposit_cannot_exceed_the_stay(client, day):
    r = client.post("/checkout", data=checkout_form(day, amount_mad="999999"))
    assert "cannot be more than the stay total" in r.text


def test_same_room_twice_in_one_checkout_counts_once(client, day):
    form = checkout_form(day, room_ids=["8", "8"], guest_counts=["1", "1"])
    r = client.post("/checkout", data=form, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/booking/")


def test_room_already_taken(client, day):
    form = checkout_form(day, check_in=d(day, 271), check_out=d(day, 273))
    assert client.post("/checkout", data=form, follow_redirects=False).status_code == 303
    form["email"] = "other.guest@example.com"
    r = client.post("/checkout", data=form)
    assert "already taken" in r.text


@pytest.mark.parametrize("action, data", [
    ("status", {"status": "cancelled"}),
    ("payments", {"amount_mad": "50", "payment_method": "CASH", "receipt_no": "R-GHOST"}),
])
def test_missing_booking_goes_back_to_the_list(desk, action, data):
    r = desk.post(f"/host/reservations/999999/{action}", data=data, follow_redirects=False)
    assert r.headers["location"] == "/host/reservations"


def test_security_headers(client):
    r = client.get("/")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "same-origin"


def test_desk_pages_are_not_cached(desk):
    assert desk.get("/host").headers["cache-control"] == "no-store"


def test_login_locks_after_five_wrong_codes(client):
    from app import host
    other = TestClient(client.app)
    try:
        for _ in range(5):
            other.post("/host/login", data={"pin": "wrong"})
        r = other.post("/host/login", data={"pin": "safir"}, follow_redirects=False)
        assert "Too many wrong codes" in r.text
    finally:
        host.failed_logins.clear()


def test_card_number_must_pass_the_check_digit(client, day):
    r = client.post("/checkout", data=checkout_form(day, card_number="4242424242424241"))
    assert "not valid" in r.text


def test_card_number_is_never_echoed_back(client, day):
    r = client.post("/checkout", data=checkout_form(day, card_number="4242424242424242", amount_mad="1"))
    assert "4242424242424242" not in r.text


def test_guest_keeps_only_last4_and_gets_an_approval_code(client, day):
    from app import db
    form = checkout_form(day, check_in=d(day, 90), check_out=d(day, 91), room_ids="9", amount_mad="400",
                         email="card.check@gmail.com", card_number="5555 5555 5555 4444",
                         card_brand="Mastercard")
    r = client.post("/checkout", data=form, follow_redirects=False)
    assert r.status_code == 303
    res_id = int(r.headers["location"].split("/booking/")[1].split("?")[0])
    row = db.one_row("SELECT c.card_last4, c.auth_code FROM payment p JOIN card_payment c USING (payment_id) "
                     "WHERE p.res_id = %s", (res_id,))
    assert row["card_last4"] == "4444" and len(row["auth_code"]) == 6


def test_rooms_too_small_for_the_party(client, day):
    r = client.get(f"/checkout?check_in={d(day, 95)}&check_out={d(day, 96)}&room_id=7&guests=4")
    assert "These rooms sleep 2 but you searched for 4 guests" in r.text


def test_guests_spread_over_the_picked_rooms(client, day):
    r = client.get(f"/checkout?check_in={d(day, 95)}&check_out={d(day, 96)}&room_id=12&room_id=7&guests=3")
    assert 'value="2" required' in r.text and 'value="1" required' in r.text


def test_closed_stay_takes_no_payment(desk):
    form = {"amount_mad": "50", "payment_method": "CASH", "currency_code": "MAD", "receipt_no": "R-CLOSED"}
    r = desk.post("/host/reservations/1/payments", data=form, follow_redirects=False)
    assert "closed" in r.headers["location"]
    assert "Save payment" not in desk.get("/host/reservations/1").text


# unicode digits like '²' pass str.isdigit() but int() and postgres refuse them
@pytest.mark.parametrize("method, path, data", [
    ("get", "/checkout?check_in={in}&check_out={out}&room_id=%C2%B2", None),
    ("post", "/find", {"res_id": "\u00b2", "email": "a@b.co", "last_name": "X"}),
    ("get", "/host/new?room_id=%C2%B2", None),
])
def test_unicode_digits_never_crash(desk, day, method, path, data):
    path = path.replace("{in}", d(day, 5)).replace("{out}", d(day, 6))
    r = getattr(desk, method)(path, data=data) if data else getattr(desk, method)(path)
    assert r.status_code in (200, 303)


def test_desk_code_is_not_on_the_login_page(client):
    page = TestClient(client.app).get("/host/login").text
    assert "<code>safir</code>" not in page and "for marking" not in page


@pytest.mark.parametrize("count, message", [("5", "sleeps at most 2 guests"), ("-3", "Enter how many guests"),
                                            ("abc", "Enter how many guests")])
def test_guest_count_is_refused_not_changed(client, day, count, message):
    r = client.post("/checkout", data=checkout_form(day, check_in=d(day, 120), check_out=d(day, 121),
                                                    room_ids="1", guest_counts=count, amount_mad="300"))
    assert message in r.text


def test_desk_guest_count_is_refused_not_changed(desk, day):
    r = desk.post("/host/new", data={"guest_id": "1", "check_in_date": d(day, 130), "check_out_date": d(day, 131),
                                     "channel": "Phone", "room_ids": "5", "guest_counts": "abc"})
    assert "Enter how many guests" in r.text


def test_card_brand_must_match_the_number(client, day):
    r = client.post("/checkout", data=checkout_form(day, card_brand="American Express"))
    assert "is not a American Express card" in r.text


def test_returning_guest_reuses_their_record(client, day):
    from app import db
    doc = "ZX445566"
    for n in (140, 150):
        form = checkout_form(day, check_in=d(day, n), check_out=d(day, n + 1), room_ids="1", guest_counts="2",
                             amount_mad="300", id_doc_number=doc, first_name="Leila", last_name="Fassi",
                             email="leila.fassi@gmail.com", city="Rabat", nationality="Moroccan")
        assert client.post("/checkout", data=form, follow_redirects=False).status_code == 303
    row = db.one_row("SELECT COUNT(*) AS n, MIN(city) AS city FROM guest WHERE id_doc_number = %s", (doc,))
    assert row["n"] == 1 and row["city"] == "Rabat"
    form["first_name"], form["check_in"], form["check_out"] = "Someone", d(day, 160), d(day, 161)
    assert "under another name" in client.post("/checkout", data=form).text


def test_desk_cannot_take_more_than_is_due(desk):
    r = desk.post("/host/reservations/159/payments", data={
        "amount_mad": "99999999", "payment_method": "CASH", "currency_code": "MAD", "receipt_no": "R-BIG"},
        follow_redirects=False)
    assert "more%20than" in r.headers["location"]


@pytest.mark.parametrize("extra, message", [
    ({"payment_method": "CASH", "currency_code": "MAD", "receipt_no": ""}, "Enter the receipt number"),
    ({"payment_method": "CASH", "currency_code": "EUR", "amount_in_currency": "1", "receipt_no": "R-EUR1"},
     "MAD per euro"),
    ({"payment_method": "TRANSFER", "bank_name": "CIH Bank", "transfer_ref": ""}, "Enter the bank reference"),
    ({"payment_method": "CARD", "card_brand": "Visa", "card_last4": "", "auth_code": "A7K2Q9"}, "last 4 digits"),
])
def test_desk_payment_details_are_checked(desk, extra, message):
    r = desk.post("/host/reservations/159/payments", data={"amount_mad": "100", **extra})
    assert message in r.text


def test_forged_error_text_is_not_shown(desk):
    r = desk.get("/host/reservations/158?error=Call%20this%20number%20to%20pay")
    assert "Call this number" not in r.text


def test_old_or_forged_desk_cookie_is_refused(client):
    import time
    from app import host
    other = TestClient(client.app)
    old = int(time.time()) - host.SESSION_SECONDS - 60
    other.cookies.set(host.HOST_COOKIE, host.desk_cookie(old))
    assert other.get("/host", follow_redirects=False).status_code == 303
    other.cookies.set(host.HOST_COOKIE, f"{int(time.time())}.forged")
    assert other.get("/host", follow_redirects=False).status_code == 303


def test_report_bad_date_reads_plainly(desk):
    assert "Enter the start date as a real date" in desk.get("/host/report?start=junk").text


def test_overpaid_booking_shows_credit(client):
    from app import db
    with db.transaction() as conn:
        payment = conn.execute("INSERT INTO payment(res_id,amount_mad,payment_method) VALUES(1,15,'CASH') RETURNING payment_id").fetchone()
        conn.execute("INSERT INTO cash_payment VALUES(%s,'MAD',15,'R-CREDIT')", (payment["payment_id"],))
    assert db.one_row("SELECT credit_mad FROM reservation_balance WHERE res_id=1")["credit_mad"] == 15

@pytest.mark.parametrize("path", ["/booking/158?k=é", "/host/reservations/158?error=test&s=é"])
def test_non_ascii_signature_is_rejected_cleanly(desk, path):
    assert desk.get(path).status_code == 200


def test_duplicate_card_receipt(desk):
    from app import db
    form = {"amount_mad": "10", "payment_method": "CARD", "card_brand": "Visa",
            "card_last4": "1234", "auth_code": "SAME42"}
    url = "/host/reservations/159/payments"
    assert desk.post(url, data=form, follow_redirects=False).headers["location"].endswith("saved=payment")
    assert "already recorded" in desk.post(url, data=form).text
    assert db.one_row("SELECT count(*) AS n FROM card_payment WHERE auth_code='SAME42'")["n"] == 1


def test_fractional_centime_is_rejected(desk):
    form = {"amount_mad": "10.005", "payment_method": "CASH", "receipt_no": "R-PRECISION"}
    assert "nearest centime" in desk.post("/host/reservations/159/payments", data=form).text


def test_incomplete_room_selections_are_atomic(desk, day):
    from app import db
    count = "SELECT count(*) AS n FROM reservation"
    before = db.one_row(count)
    form = {"guest_id": "1", "check_in_date": d(day, 200), "check_out_date": d(day, 201),
            "channel": "Phone", "room_ids": ["1", "2"], "guest_counts": ["1"]}
    assert "every room" in desk.post("/host/new", data=form).text
    guest = checkout_form(day, room_ids=["8", "999999"], guest_counts=["1", "1"])
    assert "every room" in desk.post("/checkout", data=guest).text
    assert db.one_row(count) == before


def test_future_only_category_stays_off_sale(client):
    from app import db
    with db.transaction() as conn:
        category = conn.execute("INSERT INTO room_type(type_name,bed_config,max_occupancy) VALUES('Future-only suite','king',2) RETURNING room_type_id").fetchone()["room_type_id"]
        conn.execute("INSERT INTO room(room_no,room_type_id) VALUES('FUTURE',%s)", (category,))
        conn.execute("INSERT INTO room_rate VALUES(%s,CURRENT_DATE+30,100)", (category,))
    page = client.get("/")
    assert page.status_code == 200 and "Future-only suite" not in page.text

def test_second_desk_reads_balance_after_first_payment(desk, fresh_db):
    from concurrent.futures import ThreadPoolExecutor
    import time
    import psycopg

    form = {"amount_mad": "1500", "payment_method": "CASH", "receipt_no": "R-SECOND"}
    # Use a fresh booking so this test works independently of module test order.
    with psycopg.connect(fresh_db) as conn:
        booking = conn.execute("INSERT INTO reservation(guest_id,check_in_date,check_out_date,channel) VALUES(1,CURRENT_DATE+300,CURRENT_DATE+303,'Phone') RETURNING res_id").fetchone()[0]
        conn.execute("INSERT INTO room_reservation(res_id,room_id,num_guests) VALUES(%s,7,1)", (booking,))
    with psycopg.connect(fresh_db) as conn:
        pid = conn.execute("INSERT INTO payment(res_id,amount_mad,payment_method) VALUES(%s,1500,'CASH') RETURNING payment_id", (booking,)).fetchone()[0]
        conn.execute("INSERT INTO cash_payment VALUES(%s,'MAD',1500,'R-FIRST')", (pid,))
        with ThreadPoolExecutor(max_workers=1) as pool:
            response = pool.submit(desk.post, f"/host/reservations/{booking}/payments", data=form)
            try:
                deadline = time.monotonic() + 5
                while not conn.execute("SELECT EXISTS(SELECT 1 FROM pg_stat_activity WHERE datname=current_database() AND pg_backend_pid()=ANY(pg_blocking_pids(pid)))").fetchone()[0]:
                    assert time.monotonic() < deadline, "Second desk did not wait"
                    time.sleep(.01)
            finally:
                conn.commit()
            assert "more than" in response.result(timeout=5).text
    with psycopg.connect(fresh_db) as conn:
        assert conn.execute("SELECT count(*) FROM payment WHERE res_id=%s", (booking,)).fetchone()[0] == 1
