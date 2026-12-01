from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.status import HTTP_303_SEE_OTHER

from . import db
from .property import PROPERTY, room_photo

BASE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE / "templates"))

app = FastAPI(title="MyRiad")
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")

ROOM_SLOTS = 4


def render(request: Request, name: str, **context):
    context["request"] = request
    context.setdefault("error", None)
    context.setdefault("room_slots", ROOM_SLOTS)
    context.setdefault("selected_room_ids", [])
    context.setdefault("property", PROPERTY)
    return templates.TemplateResponse(request=request, name=name, context=context)


def today():
    return db.fetch_one("SELECT business_today() AS today")["today"]


def go(path: str):
    return RedirectResponse(path, status_code=HTTP_303_SEE_OTHER)


def with_room_photos(rooms, nights: int = 1):
    out = []
    for row in rooms:
        item = dict(row)
        item["photo"] = room_photo(item.get("type_name") or "")
        rate = float(item.get("nightly_rate_mad") or 0)
        item["stay_total_mad"] = round(rate * max(nights, 1), 2)
        out.append(item)
    return out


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


def deposit_for(total: Decimal) -> Decimal:
    return (total * Decimal("0.30")).quantize(Decimal("0.01"), rounding=ROUND_CEILING)


# Guest portal


@app.get("/", response_class=HTMLResponse)
def guest_home(request: Request):
    t = today()
    return render(
        request,
        "guest/home.html",
        today=t,
        check_in=str(t),
        check_out=str(t + timedelta(days=1)),
    )


@app.get("/rooms", response_class=HTMLResponse)
def guest_rooms(
    request: Request,
    check_in: str,
    check_out: str,
    guests: int = 2,
):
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
        error = str(exc)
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
def guest_checkout_get(request: Request, check_in: str, check_out: str, room_id: int):
    room = db.fetch_one(
        """
        SELECT r.room_id, r.room_no, t.type_name, t.max_occupancy,
               rate_for_date(t.room_type_id, business_today()) AS nightly_rate_mad
        FROM room r
        JOIN room_type t ON t.room_type_id = r.room_type_id
        WHERE r.room_id = %s
        """,
        (room_id,),
    )
    if not room:
        return go("/")

    nights = max(nights_between(check_in, check_out), 1)
    total = (room["nightly_rate_mad"] or Decimal(0)) * nights
    deposit = deposit_for(total)
    room = dict(room)
    room["photo"] = room_photo(room.get("type_name") or "")

    return render(
        request,
        "guest/checkout.html",
        today=today(),
        check_in=check_in,
        check_out=check_out,
        room=room,
        nights=nights,
        total_mad=round(total, 2),
        deposit_mad=deposit,
        card_brands=db.fetch_all(
            "SELECT brand_name FROM card_brand ORDER BY brand_name"
        ),
    )


@app.post("/checkout")
def guest_checkout_post(
    request: Request,
    check_in: str = Form(...),
    check_out: str = Form(...),
    room_id: int = Form(...),
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    num_guests: int = Form(...),
    id_doc_number: str = Form(""),
    amount_mad: Decimal = Form(...),
    card_brand: str = Form(...),
    card_last4: str = Form(...),
    auth_code: str = Form(...),
):
    try:
        with db.get_conn() as conn:
            guest_id = db.add_guest(
                first_name, last_name, email, phone, id_doc_number=id_doc_number or None,
                conn=conn,
            )
            res_id = db.create_reservation(
                guest_id, check_in, check_out, "Website", [room_id], [num_guests], conn=conn,
            )
            db.add_payment(
                res_id, amount_mad, "CARD", card_brand=card_brand,
                card_last4=card_last4, auth_code=auth_code, conn=conn,
            )
            conn.execute("SELECT set_reservation_status(%s, %s)", (res_id, "confirmed"))
        return go(f"/done/{res_id}")
    except Exception as exc:
        room = db.fetch_one(
            """
            SELECT r.room_id, r.room_no, t.type_name, t.max_occupancy,
                   rate_for_date(t.room_type_id, business_today()) AS nightly_rate_mad
            FROM room r
            JOIN room_type t ON t.room_type_id = r.room_type_id
            WHERE r.room_id = %s
            """,
            (room_id,),
        )
        nights = max(nights_between(check_in, check_out), 1)
        total = ((room or {}).get("nightly_rate_mad") or Decimal(0)) * nights
        deposit = deposit_for(total)
        if room:
            room = dict(room)
            room["photo"] = room_photo(room.get("type_name") or "")
        return render(
            request,
            "guest/checkout.html",
            today=today(),
            check_in=check_in,
            check_out=check_out,
            room=room,
            nights=nights,
            total_mad=round(total, 2),
            deposit_mad=deposit,
            card_brands=db.fetch_all(
                "SELECT brand_name FROM card_brand ORDER BY brand_name"
            ),
            error=str(exc),
        )


@app.get("/done/{res_id}", response_class=HTMLResponse)
def guest_done(request: Request, res_id: int):
    booking = db.fetch_one("SELECT * FROM reservation_detail(%s)", (res_id,))
    if not booking:
        return go("/")
    return render(
        request,
        "guest/done.html",
        today=today(),
        booking=booking,
        rooms=db.fetch_all("SELECT * FROM reservation_rooms(%s)", (res_id,)),
    )


# Host desk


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
        error = str(exc)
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
    amount_mad: Decimal = Form(...),
    payment_method: str = Form(...),
    card_brand: str = Form(""),
    card_last4: str = Form(""),
    auth_code: str = Form(""),
    receipt_no: str = Form(""),
    currency_code: str = Form("MAD"),
    amount_in_currency: Decimal | None = Form(None),
    bank_name: str = Form(""),
    transfer_ref: str = Form(""),
):
    try:
        db.add_payment(
            res_id,
            amount_mad,
            payment_method,
            card_brand=card_brand,
            card_last4=card_last4,
            auth_code=auth_code,
            receipt_no=receipt_no,
            currency_code=currency_code,
            amount_in_currency=amount_in_currency,
            bank_name=bank_name,
            transfer_ref=transfer_ref,
        )
        return go(f"/host/reservations/{res_id}")
    except Exception as exc:
        return go(f"/host/reservations/{res_id}?error={quote(str(exc))}")


@app.post("/host/reservations/{res_id}/status")
def host_change_status(res_id: int, status: str = Form(...)):
    try:
        db.execute("SELECT set_reservation_status(%s, %s)", (res_id, status))
        return go(f"/host/reservations/{res_id}")
    except Exception as exc:
        return go(f"/host/reservations/{res_id}?error={quote(str(exc))}")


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
    check_out = request.query_params.get("check_out") or str(t)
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
            error=str(exc),
            **booking_form_lists(),
        )


@app.post("/host/guests")
def host_create_guest(
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(""),
    phone: str = Form(""),
    nationality: str = Form(""),
    id_doc_number: str = Form(""),
):
    db.add_guest(
        first_name,
        last_name,
        email or None,
        phone or None,
        nationality or None,
        id_doc_number or None,
    )
    return go("/host/new")
