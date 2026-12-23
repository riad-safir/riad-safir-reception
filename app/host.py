import hmac
import os
import time
from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from . import db
from . import queries as q
from .web import (clean_email, clean_id_doc, clean_name, clean_place, go, join_phone, message_ok,
                  message_sig, parse_amount, parse_date, parse_stay, public_error, render, save_payment,
                  sign, to_int, today)

router = APIRouter(prefix="/host")

HOST_PIN = os.environ.get("HOST_PIN", "safir")
HOST_COOKIE = "myriad_host"
SESSION_SECONDS = 12 * 3600  # one desk shift, then the code is asked again
SECURE_COOKIE = os.environ.get("MYRIAD_HTTPS") == "1"  # set it once the site runs on https
MAX_ID = 2**31 - 1  # biggest postgres INTEGER
MAX_TRIES, LOCK_SECONDS = 5, 300
failed_logins = {}

# R10 buttons for each status but the trigger is what really enforces it
NEXT_STATUS = {
    "pending": ["confirmed", "cancelled"],
    "confirmed": ["checked-in", "cancelled"],
    "checked-in": ["checked-out"],
}


def desk_cookie(issued: int) -> str:
    # the login time is signed with the code, so changing HOST_PIN logs every desk out
    return f"{issued}.{sign(f'host:{HOST_PIN}:{issued}')}"


def is_host(request: Request) -> bool:
    cookie = request.cookies.get(HOST_COOKIE) or ""
    issued = to_int(cookie.split(".")[0])
    if issued is None or not 0 <= time.time() - issued <= SESSION_SECONDS:
        return False
    return hmac.compare_digest(cookie.encode(), desk_cookie(issued).encode())


def back_to(res_id, key, value):
    url = f"/host/reservations/{res_id}?{key}={quote(value)}"
    if key == "error":
        url += f"&s={message_sig(value)}"
    return go(url)


def find_booking(res_id):
    return db.one_row(q.BOOKING, (res_id,)) if 0 < res_id <= MAX_ID else None


def locked_out(ip):
    now = time.monotonic()
    recent = [t for t in failed_logins.get(ip, []) if now - t < LOCK_SECONDS]
    if recent:
        failed_logins[ip] = recent
    else:
        failed_logins.pop(ip, None)
    return len(recent) >= MAX_TRIES


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if is_host(request):
        return go("/host")
    return render(request, "host/login.html", today=today())


@router.post("/login")
def login(request: Request, pin: str = Form("")):
    ip = request.client.host if request.client else "unknown"
    if locked_out(ip):
        return render(request, "host/login.html", today=today(),
                      error="Too many wrong codes. Wait five minutes and try again.")
    if not hmac.compare_digest(pin.strip().encode(), HOST_PIN.encode()):
        failed_logins.setdefault(ip, []).append(time.monotonic())
        return render(request, "host/login.html", today=today(), error="Wrong desk code.")
    failed_logins.pop(ip, None)
    response = go("/host")
    response.set_cookie(HOST_COOKIE, desk_cookie(int(time.time())), max_age=SESSION_SECONDS,
                        httponly=True, samesite="lax", secure=SECURE_COOKIE)
    return response


@router.post("/logout")
def logout():
    response = go("/host/login")
    response.delete_cookie(HOST_COOKIE)
    return response


@router.get("", response_class=HTMLResponse)
def overview(request: Request):
    t = today()
    free = db.all_rows(q.FREE_ROOMS, {"check_in": t, "check_out": t + timedelta(days=1)})
    return render(request, "host/overview.html", today=t,
                  arrivals=db.all_rows(q.ARRIVALS_TODAY), free_tonight=len(free),
                  bookings=db.all_rows(q.BOOKINGS, {"status": "open"}))


@router.get("/arrivals", response_class=HTMLResponse)
def arrivals(request: Request):
    return render(request, "host/arrivals.html", today=today(), rows=db.all_rows(q.ARRIVALS_TODAY))


@router.get("/reservations", response_class=HTMLResponse)
def bookings(request: Request, status: str = "open"):
    if status not in ("open", "all", "pending", "confirmed", "checked-in", "checked-out", "cancelled"):
        status = "open"
    return render(request, "host/reservations.html", today=today(), status=status,
                  rows=db.all_rows(q.BOOKINGS, {"status": status}))


@router.get("/reservations/{res_id}", response_class=HTMLResponse)
def booking_detail(request: Request, res_id: int):
    error = request.query_params.get("error")
    booking = find_booking(res_id)
    if not booking:
        return go("/host/reservations")
    return render(request, "host/reservation_detail.html", today=today(), booking=booking,
                  rooms=db.all_rows(q.BOOKING_ROOMS, (res_id,)),
                  payments=db.all_rows(q.BOOKING_PAYMENTS, (res_id,)),
                  next_status=NEXT_STATUS.get(booking["status"], []),
                  error=error if message_ok(error, request.query_params.get("s")) else None,
                  saved=request.query_params.get("saved"))


@router.post("/reservations/{res_id}/payments")
async def add_payment(request: Request, res_id: int):
    if not 0 < res_id <= MAX_ID:
        return go("/host/reservations")
    form = await request.form()
    try:
        amount = parse_amount(form.get("amount_mad"))
        with db.transaction() as conn:
            # lock first, then read the balance, so two desks cannot take the same money
            conn.execute(q.LOCK_WRITES)
            if not conn.execute(q.LOCK_BOOKING, (res_id,)).fetchone():
                return go("/host/reservations")
            booking = conn.execute(q.BOOKING, (res_id,)).fetchone()
            if booking["status"] in ("checked-out", "cancelled"):
                raise ValueError("This stay is closed so it takes no new payments.")
            due = booking["balance_due_mad"]
            # the desk takes what is owed. money above the charge would sit as a credit
            if due <= 0:
                raise ValueError("Nothing is due on this booking.")
            if amount > due:
                raise ValueError(f"That is more than the {due:,.2f} MAD still due.")
            save_payment(conn, res_id, amount, form.get("payment_method"), form)
        return back_to(res_id, "saved", "payment")
    except Exception as exc:
        return back_to(res_id, "error", public_error(exc))


@router.post("/reservations/{res_id}/status")
def change_status(res_id: int, status: str = Form("")):
    if not find_booking(res_id):
        return go("/host/reservations")
    try:
        with db.transaction() as conn:
            conn.execute(q.SET_STATUS, (status, res_id))
        return back_to(res_id, "saved", "status")
    except Exception as exc:
        return back_to(res_id, "error", public_error(exc))


@router.get("/availability", response_class=HTMLResponse)
def availability(request: Request, check_in: str = "", check_out: str = ""):
    t = today()
    check_in = check_in or str(t)
    check_out = check_out or str(t + timedelta(days=1))
    rooms, error = None, None
    if "check_in" in request.query_params:
        try:
            parse_stay(check_in, check_out, allow_past=True)
            rooms = db.all_rows(q.FREE_ROOMS, {"check_in": check_in, "check_out": check_out})
        except Exception as exc:
            rooms, error = [], public_error(exc)
    return render(request, "host/availability.html", today=t, check_in=check_in,
                  check_out=check_out, rooms=rooms, error=error)


def new_booking_page(request, check_in, check_out, selected=(), error=None, form=None, people=()):
    return render(request, "host/new_booking.html", today=today(), check_in=check_in,
                  check_out=check_out, selected_room_ids=list(selected), people=list(people), error=error,
                  form=form or {}, guests=db.all_rows(q.GUESTS), rooms=db.all_rows(q.ROOMS),
                  new_guest=request.query_params.get("new_guest"))


@router.get("/new", response_class=HTMLResponse)
def new_booking_form(request: Request):
    t = today()
    selected = [i for i in (to_int(v) for v in request.query_params.getlist("room_id")) if i is not None]
    return new_booking_page(request, request.query_params.get("check_in") or str(t),
                            request.query_params.get("check_out") or str(t + timedelta(days=1)),
                            selected)


@router.post("/new")
async def new_booking(request: Request):
    form = await request.form()
    check_in, check_out = str(form.get("check_in_date") or ""), str(form.get("check_out_date") or "")
    pairs = [(to_int(r), to_int(n)) for r, n in zip(form.getlist("room_ids"), form.getlist("guest_counts"))
             if to_int(r) is not None]
    try:
        slots = form.getlist("room_ids")
        counts = form.getlist("guest_counts")
        if len(slots) != len(counts) or any(r and to_int(r) is None for r in slots):
            raise ValueError("Select a valid room and guest count for every room.")
        guest_id = to_int(form.get("guest_id"))
        if guest_id is None:
            raise ValueError("Pick a guest first.")
        if any(n is None for _, n in pairs):
            raise ValueError("Enter how many guests stay in each room.")
        # only the format here. the order of the dates is left to the
        # reservation_stay_dates CHECK so the desk sees the database refuse it
        parse_date(check_in, "the check-in date")
        parse_date(check_out, "the check-out date")
        # no room picked still goes to the database so you see R2 refuse it
        with db.transaction() as conn:
            res_id = conn.execute(q.ADD_BOOKING, (guest_id, check_in, check_out, form.get("channel"),
                                                  (form.get("special_requests") or "").strip() or None)
                                  ).fetchone()["res_id"]
            for room_id, people in pairs:
                conn.execute(q.ADD_ROOM_LINE, (res_id, room_id, people))
        return go(f"/host/reservations/{res_id}?saved=booking")
    except Exception as exc:
        return new_booking_page(request, check_in, check_out, [r for r, _ in pairs],
                                error=public_error(exc), form={k: str(v) for k, v in form.items()},
                                people=[n for _, n in pairs])


@router.post("/guests")
def add_guest(request: Request, first_name: str = Form(""), last_name: str = Form(""),
              email: str = Form(""), phone_country: str = Form("+212"), phone_local: str = Form(""),
              nationality: str = Form(""), city: str = Form(""), id_doc_number: str = Form("")):
    try:
        values = (clean_name(first_name, "First name"), clean_name(last_name, "Last name"),
                  clean_email(email, required=False), join_phone(phone_country, phone_local, required=False),
                  clean_place(nationality, "Nationality", 40), clean_place(city, "Home city", 60),
                  clean_id_doc(id_doc_number))
        with db.transaction() as conn:
            guest_id = conn.execute(q.ADD_GUEST, values).fetchone()["guest_id"]
        return go(f"/host/new?new_guest={guest_id}")
    except Exception as exc:
        t = today()
        return new_booking_page(request, str(t), str(t + timedelta(days=1)), error=public_error(exc))


@router.get("/report", response_class=HTMLResponse)
def report(request: Request, start: str = "2026-06-01", end: str = "2026-12-01"):
    # the hard query (Q4) for the period picked on screen
    error, rows = None, []
    try:
        start_d, end_d = parse_date(start, "the start date"), parse_date(end, "the end date")
        if end_d <= start_d:
            raise ValueError("The end date must be after the start date.")
        rows = db.all_rows(q.ROOM_TYPE_REPORT, {"start": start_d, "end": end_d})
    except Exception as exc:
        error = public_error(exc)
    totals = {
        "rooms": sum(r["rooms"] for r in rows),
        "nights_sold": sum(r["nights_sold"] for r in rows),
        "revenue_mad": sum(r["revenue_mad"] for r in rows),
    }
    return render(request, "host/report.html", today=today(), start=start, end=end,
                  rows=rows, totals=totals, error=error)
