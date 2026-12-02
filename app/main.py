import math
import os
import re
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.status import HTTP_303_SEE_OTHER

from . import db
from .property import PROPERTY, room_photo, room_type_meta

BASE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE / "templates"))

HOST_PIN = os.environ.get("HOST_PIN", "safir")
HOST_COOKIE = "myriad_host"


def money(value):
    if value is None or value == "":
        return ""
    amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{amount:.2f}"


def _as_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def pretty_date(value):
    d = _as_date(value)
    if not d:
        return ""
    return f"{d.day} {d.strftime('%b %Y')}"


def stay_span(check_in, check_out=None):
    a = _as_date(check_in)
    b = _as_date(check_out) if check_out is not None else None
    if not a:
        return ""
    if not b:
        return pretty_date(a)
    if a.year == b.year and a.month == b.month:
        return f"{a.day} to {b.day} {a.strftime('%b %Y')}"
    if a.year == b.year:
        return f"{a.day} {a.strftime('%b')} to {b.day} {b.strftime('%b %Y')}"
    return f"{pretty_date(a)} to {pretty_date(b)}"


def deposit_required_mad(stay_total: float) -> float:
    return round(math.ceil(float(stay_total) * 30) / 100, 2)


def clean_id_doc(value: str) -> str | None:
    text = (value or "").strip()
    if not text:
        return None
    if len(text) < 4 or len(text) > 40 or not re.fullmatch(r"[A-Za-z0-9\- ]+", text):
        raise ValueError("Id / passport needs 4 to 40 letters or numbers")
    return text


def public_error(exc) -> str:
    if exc is None:
        return ""
    raw = str(exc)
    raw = raw.split("CONTEXT:")[0]
    raw = raw.split("DETAIL:")[0]
    raw = raw.split("HINT:")[0]
    raw = raw.split("\n")[0].strip()
    raw = re.sub(r"^\([^)]+\)\s*", "", raw)
    lower = raw.lower()

    if "held by an overlapping" in lower or "overlapping reservation" in lower:
        return "That room is no longer free for these dates. Choose another room or other dates."
    if "need at least" in lower and "paid" in lower:
        return "Deposit is too low. Pay at least the required deposit to confirm."
    if "collect the remaining" in lower:
        return "Balance is still due. Collect the remaining amount first."
    if "allows 1 to" in lower or "occupancy" in lower:
        return "Too many guests for that room type."
    if "pick a card brand" in lower:
        return "Choose a card brand from the list."
    if "last4" in lower:
        return "Card last 4 digits must be exactly 4 numbers."
    if "auth" in lower and "card" in lower:
        return "Enter a valid card auth code."
    if "cash needs a receipt" in lower or "receipt" in lower and "cash" in lower:
        return "Cash needs a receipt number."
    if "pick a bank" in lower:
        return "Choose a bank from the list."
    if "transfer reference" in lower or "transfer ref" in lower:
        return "Enter a valid transfer reference."
    if "mad cash" in lower and "match" in lower:
        return "For MAD cash, the amounts must match."
    if "cash currency" in lower:
        return "Cash currency must be MAD or EUR."
    if "cash amount in currency" in lower:
        return "Cash amount in currency must be a valid value."
    if "euros received" in lower:
        return "For EUR cash, enter the euros received."
    if "cannot move from" in lower:
        return "That status change is not allowed from the current booking state."
    if "id / passport" in lower:
        return raw
    if "deposit must be at least" in lower:
        return raw
    if "room not found" in lower:
        return "That room was not found. Start again from the property page."
    if not raw:
        return "Something went wrong. Try again or pick other dates."
    if "pl/pgsql" in lower or "sqlstate" in lower or "line " in lower:
        return "Something went wrong with this booking. Try again or pick other dates."
    return raw


templates.env.filters["money"] = money
templates.env.filters["pretty_date"] = pretty_date
templates.env.filters["stay_span"] = stay_span

app = FastAPI(title="MyRiad")
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")

ROOM_SLOTS = 4


@app.middleware("http")
async def host_gate(request: Request, call_next):
    path = request.url.path
    if path.startswith("/host") and path != "/host/login":
        if request.cookies.get(HOST_COOKIE) != "1":
            return RedirectResponse("/host/login", status_code=HTTP_303_SEE_OTHER)
    return await call_next(request)


def render(request: Request, name: str, **context):
    context["request"] = request
    if context.get("error"):
        context["error"] = public_error(context["error"])
    else:
        context.setdefault("error", None)
    context.setdefault("room_slots", ROOM_SLOTS)
    context.setdefault("selected_room_ids", [])
    context.setdefault("property", PROPERTY)
    context.setdefault("form", {})
    return templates.TemplateResponse(request=request, name=name, context=context)


def today():
    return db.fetch_one("SELECT business_today() AS today")["today"]


def go(path: str):
    return RedirectResponse(path, status_code=HTTP_303_SEE_OTHER)


def with_room_photos(rooms, nights: int = 1):
    out = []
    for row in rooms:
        item = dict(row)
        type_name = item.get("type_name") or ""
        meta = room_type_meta(type_name)
        item["photo"] = room_photo(type_name)
        item["slug"] = meta.get("slug") or ""
        item["label"] = meta["label"]
        item["blurb"] = meta["blurb"]
        item["detail"] = meta.get("detail") or []
        item["notes"] = meta.get("notes") or []
        item["feats"] = meta["feats"]
        item["photos"] = meta.get("photos") or [{"src": item["photo"], "label": item["label"]}]
        rate = float(item.get("nightly_rate_mad") or 0)
        item["stay_total_mad"] = round(rate * max(nights, 1), 2)
        out.append(item)
    return out


def load_room_types():
    rows = db.fetch_all(
        """
        SELECT t.type_name,
               t.bed_config,
               t.max_occupancy,
               t.has_balcony,
               t.description,
               rate_for_date(t.room_type_id, business_today()) AS nightly_rate_mad
        FROM room_type t
        ORDER BY rate_for_date(t.room_type_id, business_today()), t.type_name
        """
    )
    return with_room_photos(rows)


def booking_form_lists():
    return {
        "guests": db.fetch_all(
            "SELECT * FROM guest_directory ORDER BY last_name, first_name"
        ),
        "rooms": db.fetch_all("SELECT * FROM room_directory ORDER BY room_no"),
    }


def picked_rooms(room_ids: list[str], guest_counts: list[str]):
    rooms = []
    counts = []
    for raw_id, raw_count in zip(room_ids, guest_counts):
        if not raw_id or not str(raw_id).strip():
            continue
        rooms.append(int(raw_id))
        counts.append(int(raw_count))
    return rooms, counts


def nights_between(check_in: str, check_out: str) -> int:
    start = date.fromisoformat(check_in)
    end = date.fromisoformat(check_out)
    return (end - start).days


def load_guest_rooms(room_ids: list[int], nights: int, guest_counts: list[int] | None = None):
    rooms = []
    for i, room_id in enumerate(room_ids):
        row = db.fetch_one(
            """
            SELECT r.room_id, r.room_no, t.type_name, t.max_occupancy,
                   rate_for_date(t.room_type_id, business_today()) AS nightly_rate_mad
            FROM room r
            JOIN room_type t ON t.room_type_id = r.room_type_id
            WHERE r.room_id = %s
            """,
            (room_id,),
        )
        if not row:
            continue
        item = dict(row)
        item["photo"] = room_photo(item.get("type_name") or "")
        max_occ = int(item.get("max_occupancy") or 1)
        if guest_counts and i < len(guest_counts):
            people = max(1, min(int(guest_counts[i]), max_occ))
        else:
            people = min(2, max_occ)
        item["people"] = people
        item["stay_total_mad"] = round(float(item["nightly_rate_mad"] or 0) * nights, 2)
        rooms.append(item)
    return rooms


def checkout_page(request: Request, check_in, check_out, rooms, nights, form=None, error=None):
    total = round(sum(float(r["stay_total_mad"]) for r in rooms), 2)
    deposit = deposit_required_mad(total)
    return render(
        request,
        "guest/checkout.html",
        today=today(),
        check_in=check_in,
        check_out=check_out,
        rooms=rooms,
        nights=nights,
        total_mad=total,
        deposit_mad=deposit,
        card_brands=db.fetch_all(
            "SELECT brand_name FROM card_brand ORDER BY brand_name"
        ),
        form=form or {},
        error=error,
    )


@app.get("/", response_class=HTMLResponse)
def guest_home(request: Request):
    t = today()
    return render(
        request,
        "guest/home.html",
        today=t,
        check_in=str(t),
        check_out=str(t + timedelta(days=1)),
        room_types=load_room_types(),
    )


@app.get("/rooms", response_class=HTMLResponse)
def guest_rooms(
    request: Request,
    check_in: str,
    check_out: str,
    guests: int = 2,
):
    guests = max(1, min(int(guests or 2), 8))
    try:
        nights = max(nights_between(check_in, check_out), 1)
        rooms = with_room_photos(
            db.fetch_all(
                "SELECT * FROM rooms_available(%s::date, %s::date)",
                (check_in, check_out),
            ),
            nights,
        )
        error = None
    except Exception as exc:
        nights = 1
        rooms = []
        error = public_error(exc)
    return render(
        request,
        "guest/rooms.html",
        today=today(),
        check_in=check_in,
        check_out=check_out,
        guests=guests,
        nights=nights,
        rooms=rooms,
        error=error,
    )


@app.get("/checkout", response_class=HTMLResponse)
def guest_checkout_get(request: Request):
    check_in = request.query_params.get("check_in")
    check_out = request.query_params.get("check_out")
    if not check_in or not check_out:
        return go("/")
    room_ids = []
    for value in request.query_params.getlist("room_id"):
        try:
            room_ids.append(int(value))
        except ValueError:
            continue
    room_ids = list(dict.fromkeys(room_ids))
    if not room_ids:
        return go(f"/rooms?check_in={check_in}&check_out={check_out}")
    nights = max(nights_between(check_in, check_out), 1)
    rooms = load_guest_rooms(room_ids, nights)
    if not rooms:
        return go(f"/rooms?check_in={check_in}&check_out={check_out}")
    return checkout_page(request, check_in, check_out, rooms, nights)


@app.post("/checkout")
async def guest_checkout_post(request: Request):
    form = await request.form()
    check_in = str(form["check_in"])
    check_out = str(form["check_out"])
    first_name = str(form["first_name"])
    last_name = str(form["last_name"])
    email = str(form["email"])
    phone = str(form["phone"])
    id_doc_number = str(form.get("id_doc_number") or "")
    amount_mad = float(form["amount_mad"])
    card_brand = str(form["card_brand"])
    card_last4 = str(form["card_last4"])
    auth_code = str(form["auth_code"])
    room_ids_raw = [str(v) for v in form.getlist("room_ids")]
    guest_counts_raw = [str(v) for v in form.getlist("guest_counts")]
    keep = {
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
        "phone": phone,
        "id_doc_number": id_doc_number,
        "amount_mad": amount_mad,
        "card_brand": card_brand,
        "card_last4": card_last4,
        "auth_code": auth_code,
    }
    try:
        room_ids, guest_counts = picked_rooms(room_ids_raw, guest_counts_raw)
        if not room_ids:
            raise ValueError("Pick at least one room")
        nights = max(nights_between(check_in, check_out), 1)
        rooms = load_guest_rooms(room_ids, nights, guest_counts)
        if len(rooms) != len(room_ids):
            raise ValueError("Room not found")
        total = round(sum(float(r["stay_total_mad"]) for r in rooms), 2)
        deposit = deposit_required_mad(total)
        if float(amount_mad) + 1e-9 < deposit:
            raise ValueError(
                f"Deposit must be at least {money(deposit)} MAD (30% of the stay)."
            )
        doc = clean_id_doc(id_doc_number)
        counts = [int(r["people"]) for r in rooms]
        ids = [int(r["room_id"]) for r in rooms]

        with db.get_conn() as conn:
            guest_id = db.add_guest(
                first_name,
                last_name,
                email,
                phone,
                None,
                doc,
                conn=conn,
            )
            res_id = db.create_reservation(
                guest_id,
                check_in,
                check_out,
                "Website",
                ids,
                counts,
                conn=conn,
            )
            db.add_payment(
                res_id,
                amount_mad,
                "CARD",
                card_brand=card_brand,
                card_last4=card_last4,
                auth_code=auth_code,
                conn=conn,
            )
            db.execute(
                "SELECT set_reservation_status(%s, %s)",
                (res_id, "confirmed"),
                conn=conn,
            )
        return go(f"/booking/{res_id}")
    except Exception as exc:
        nights = max(nights_between(check_in, check_out), 1)
        try:
            room_ids, guest_counts = picked_rooms(room_ids_raw, guest_counts_raw)
        except Exception:
            room_ids, guest_counts = [], []
        rooms = load_guest_rooms(room_ids, nights, guest_counts) if room_ids else []
        if not rooms:
            return go(f"/rooms?check_in={check_in}&check_out={check_out}")
        return checkout_page(
            request,
            check_in,
            check_out,
            rooms,
            nights,
            form=keep,
            error=public_error(exc),
        )


@app.get("/done/{res_id}", response_class=HTMLResponse)
def guest_done(request: Request, res_id: int):
    return go(f"/booking/{res_id}")


@app.get("/find", response_class=HTMLResponse)
def guest_find_get(request: Request):
    return render(request, "guest/find.html", today=today())


@app.post("/find", response_class=HTMLResponse)
def guest_find_post(
    request: Request,
    res_id: str = Form(...),
    email: str = Form(...),
    last_name: str = Form(...),
):
    email_clean = (email or "").strip()
    last_clean = (last_name or "").strip()
    form = {"res_id": res_id, "email": email_clean, "last_name": last_clean}
    try:
        booking_id = int((res_id or "").strip())
    except ValueError:
        return render(
            request,
            "guest/find.html",
            today=today(),
            error="Enter a valid reservation number.",
            **form,
        )

    row = db.fetch_one(
        """
        SELECT r.res_id
        FROM reservation r
        JOIN guest g ON g.guest_id = r.guest_id
        WHERE r.res_id = %s
          AND lower(btrim(coalesce(g.email, ''))) = lower(btrim(%s))
          AND lower(btrim(g.last_name)) = lower(btrim(%s))
        """,
        (booking_id, email_clean, last_clean),
    )
    if not row:
        return render(
            request,
            "guest/find.html",
            today=today(),
            error="No booking matches that number email and last name.",
            res_id=str(booking_id),
            email=email_clean,
            last_name=last_clean,
        )
    return go(f"/booking/{row['res_id']}")


@app.get("/booking/{res_id}", response_class=HTMLResponse)
def guest_booking(request: Request, res_id: int):
    booking = db.fetch_one("SELECT * FROM reservation_detail(%s)", (res_id,))
    if not booking:
        return go("/")
    return render(
        request,
        "guest/done.html",
        today=today(),
        booking=booking,
        rooms=db.fetch_all("SELECT * FROM reservation_rooms(%s)", (res_id,)),
        payments=db.fetch_all("SELECT * FROM reservation_payments(%s)", (res_id,)),
    )


@app.get("/host/login", response_class=HTMLResponse)
def host_login_get(request: Request):
    if request.cookies.get(HOST_COOKIE) == "1":
        return go("/host")
    return render(request, "host/login.html", today=today())


@app.post("/host/login")
def host_login_post(request: Request, pin: str = Form(...)):
    if pin.strip() != HOST_PIN:
        return render(
            request,
            "host/login.html",
            today=today(),
            error="Wrong desk code",
        )
    response = go("/host")
    response.set_cookie(HOST_COOKIE, "1", httponly=True, samesite="lax")
    return response


@app.post("/host/logout")
def host_logout():
    response = go("/host/login")
    response.delete_cookie(HOST_COOKIE)
    return response


@app.get("/host", response_class=HTMLResponse)
def host_overview(request: Request):
    free = db.fetch_all(
        "SELECT * FROM rooms_available(business_today(), business_today() + 1)"
    )
    return render(
        request,
        "host/overview.html",
        today=today(),
        arrivals=db.fetch_all("SELECT * FROM expected_arrivals()"),
        free_tonight=len(free),
        bookings=db.fetch_all("SELECT * FROM active_reservations ORDER BY res_id"),
    )


@app.get("/host/availability", response_class=HTMLResponse)
def host_availability_get(request: Request):
    t = today()
    return render(
        request,
        "host/availability.html",
        today=t,
        check_in=str(t),
        check_out=str(t + timedelta(days=1)),
        rooms=None,
    )


@app.post("/host/availability", response_class=HTMLResponse)
def host_availability_post(
    request: Request,
    check_in: str = Form(...),
    check_out: str = Form(...),
):
    try:
        rooms = db.fetch_all(
            "SELECT * FROM rooms_available(%s::date, %s::date)",
            (check_in, check_out),
        )
        error = None
    except Exception as exc:
        rooms = []
        error = public_error(exc)
    return render(
        request,
        "host/availability.html",
        today=today(),
        check_in=check_in,
        check_out=check_out,
        rooms=rooms,
        error=error,
    )


@app.get("/host/reservations", response_class=HTMLResponse)
def host_reservations(request: Request):
    return render(
        request,
        "host/reservations.html",
        today=today(),
        rows=db.fetch_all("SELECT * FROM reservation_summary ORDER BY res_id"),
    )


@app.get("/host/reservations/{res_id}", response_class=HTMLResponse)
def host_reservation_detail(request: Request, res_id: int):
    booking = db.fetch_one("SELECT * FROM reservation_detail(%s)", (res_id,))
    if not booking:
        return go("/host/reservations")

    next_status = {
        "pending": ["confirmed", "cancelled"],
        "confirmed": ["checked-in", "cancelled"],
        "checked-in": ["checked-out"],
    }
    return render(
        request,
        "host/reservation_detail.html",
        today=today(),
        booking=booking,
        rooms=db.fetch_all("SELECT * FROM reservation_rooms(%s)", (res_id,)),
        payments=db.fetch_all("SELECT * FROM reservation_payments(%s)", (res_id,)),
        card_brands=db.fetch_all(
            "SELECT brand_name FROM card_brand ORDER BY brand_name"
        ),
        banks=db.fetch_all("SELECT bank_name FROM bank ORDER BY bank_name"),
        next_status=next_status.get(booking["status"], []),
        error=request.query_params.get("error"),
    )


@app.post("/host/reservations/{res_id}/payments")
def host_add_payment(
    res_id: int,
    amount_mad: float = Form(...),
    payment_method: str = Form(...),
    card_brand: str = Form(""),
    card_last4: str = Form(""),
    auth_code: str = Form(""),
    receipt_no: str = Form(""),
    bank_name: str = Form(""),
    transfer_ref: str = Form(""),
    currency_code: str = Form("MAD"),
    amount_in_currency: str = Form(""),
):
    try:
        method = (payment_method or "").strip().upper()
        currency = (currency_code or "MAD").strip().upper() or "MAD"
        cash_amount = None
        if amount_in_currency.strip():
            cash_amount = float(amount_in_currency)
        if method == "CASH" and currency == "EUR" and cash_amount is None:
            raise ValueError("For EUR cash, enter the euros received.")
        db.add_payment(
            res_id,
            amount_mad,
            method,
            card_brand=card_brand,
            card_last4=card_last4,
            auth_code=auth_code,
            receipt_no=receipt_no,
            bank_name=bank_name,
            transfer_ref=transfer_ref,
            currency_code=currency,
            amount_in_currency=cash_amount,
        )
        return go(f"/host/reservations/{res_id}")
    except Exception as exc:
        return go(f"/host/reservations/{res_id}?error={quote(public_error(exc))}")


@app.post("/host/reservations/{res_id}/status")
def host_change_status(res_id: int, status: str = Form(...)):
    try:
        db.execute("SELECT set_reservation_status(%s, %s)", (res_id, status))
        return go(f"/host/reservations/{res_id}")
    except Exception as exc:
        return go(f"/host/reservations/{res_id}?error={quote(public_error(exc))}")


@app.get("/host/arrivals", response_class=HTMLResponse)
def host_arrivals(request: Request):
    return render(
        request,
        "host/arrivals.html",
        today=today(),
        rows=db.fetch_all("SELECT * FROM expected_arrivals()"),
    )


@app.get("/host/new", response_class=HTMLResponse)
def host_new_get(request: Request):
    t = today()
    check_in = request.query_params.get("check_in") or str(t)
    check_out = request.query_params.get("check_out") or str(t + timedelta(days=1))
    selected = []
    for value in request.query_params.getlist("room_id"):
        try:
            selected.append(int(value))
        except ValueError:
            pass
    return render(
        request,
        "host/new_booking.html",
        today=t,
        check_in=check_in,
        check_out=check_out,
        selected_room_ids=selected,
        **booking_form_lists(),
    )


@app.post("/host/new")
async def host_new_post(request: Request):
    form = await request.form()
    guest_id = int(form["guest_id"])
    check_in_date = str(form["check_in_date"])
    check_out_date = str(form["check_out_date"])
    channel = str(form.get("channel") or "Direct")
    room_ids = [str(v) for v in form.getlist("room_ids")]
    guest_counts = [str(v) for v in form.getlist("guest_counts")]

    try:
        rooms, counts = picked_rooms(room_ids, guest_counts)
        if not rooms:
            raise ValueError("Pick at least one room")
        res_id = db.create_reservation(
            guest_id,
            check_in_date,
            check_out_date,
            channel,
            rooms,
            counts,
        )
        return go(f"/host/reservations/{res_id}")
    except Exception as exc:
        return render(
            request,
            "host/new_booking.html",
            today=today(),
            check_in=check_in_date,
            check_out=check_out_date,
            selected_room_ids=rooms if "rooms" in locals() else [],
            error=public_error(exc),
            **booking_form_lists(),
        )


@app.post("/host/guests")
def host_create_guest(
    request: Request,
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(""),
    phone: str = Form(""),
    nationality: str = Form(""),
    id_doc_number: str = Form(""),
):
    try:
        doc = clean_id_doc(id_doc_number) if id_doc_number.strip() else None
        db.add_guest(
            first_name.strip(),
            last_name.strip(),
            email.strip() or None,
            phone.strip() or None,
            nationality.strip() or None,
            doc,
        )
        return go("/host/new")
    except Exception as exc:
        t = today()
        return render(
            request,
            "host/new_booking.html",
            today=t,
            check_in=str(t),
            check_out=str(t + timedelta(days=1)),
            error=public_error(exc),
            **booking_form_lists(),
        )
