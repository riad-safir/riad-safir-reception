from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.status import HTTP_303_SEE_OTHER

from . import db

BASE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE / "templates"))

app = FastAPI(title="MyRiad")
app.mount("/static", StaticFiles(directory=str(BASE / "static")), name="static")

ROOM_SLOTS = 4


def render(request: Request, name: str, **context):
    context["request"] = request
    context.setdefault("error", None)
    context.setdefault("room_slots", ROOM_SLOTS)
    return templates.TemplateResponse(request=request, name=name, context=context)


def today():
    return db.fetch_one("SELECT business_today() AS today")["today"]


def go(path: str):
    return RedirectResponse(path, status_code=HTTP_303_SEE_OTHER)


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


@app.get("/", response_class=HTMLResponse)
def overview(request: Request):
    free = db.fetch_all(
        "SELECT * FROM rooms_available(business_today(), business_today() + 1)"
    )
    return render(
        request,
        "overview.html",
        today=today(),
        arrivals=db.fetch_all("SELECT * FROM expected_arrivals()"),
        free_tonight=len(free),
        bookings=db.fetch_all("SELECT * FROM active_reservations ORDER BY res_id"),
    )


@app.get("/availability", response_class=HTMLResponse)
def availability_get(request: Request):
    t = today()
    return render(
        request,
        "availability.html",
        today=t,
        check_in=str(t),
        check_out=str(t),
        rooms=None,
    )


@app.post("/availability", response_class=HTMLResponse)
def availability_post(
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
        "availability.html",
        today=today(),
        check_in=check_in,
        check_out=check_out,
        rooms=rooms,
        error=error,
    )


@app.get("/reservations", response_class=HTMLResponse)
def reservations(request: Request):
    return render(
        request,
        "reservations.html",
        today=today(),
        rows=db.fetch_all("SELECT * FROM reservation_summary ORDER BY res_id"),
    )


@app.get("/reservations/{res_id}", response_class=HTMLResponse)
def reservation_detail_page(request: Request, res_id: int):
    booking = db.fetch_one("SELECT * FROM reservation_detail(%s)", (res_id,))
    if not booking:
        return go("/reservations")

    next_status = {
        "pending": ["confirmed", "cancelled"],
        "confirmed": ["checked-in", "cancelled"],
        "checked-in": ["checked-out"],
    }
    return render(
        request,
        "reservation_detail.html",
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


@app.post("/reservations/{res_id}/payments")
def add_payment_route(
    res_id: int,
    amount_mad: float = Form(...),
    payment_method: str = Form(...),
    card_brand: str = Form(""),
    card_last4: str = Form(""),
    auth_code: str = Form(""),
    receipt_no: str = Form(""),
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
            bank_name=bank_name,
            transfer_ref=transfer_ref,
        )
        return go(f"/reservations/{res_id}")
    except Exception as exc:
        return go(f"/reservations/{res_id}?error={quote(str(exc))}")


@app.post("/reservations/{res_id}/status")
def change_status(res_id: int, status: str = Form(...)):
    try:
        db.execute("SELECT set_reservation_status(%s, %s)", (res_id, status))
        return go(f"/reservations/{res_id}")
    except Exception as exc:
        return go(f"/reservations/{res_id}?error={quote(str(exc))}")


@app.get("/arrivals", response_class=HTMLResponse)
def arrivals(request: Request):
    return render(
        request,
        "arrivals.html",
        today=today(),
        rows=db.fetch_all("SELECT * FROM expected_arrivals()"),
    )


@app.get("/new", response_class=HTMLResponse)
def new_reservation_get(request: Request):
    t = today()
    return render(
        request,
        "new_booking.html",
        today=t,
        check_in=str(t),
        check_out=str(t),
        **booking_form_lists(),
    )


@app.post("/new")
async def new_reservation_post(request: Request):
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
        return go(f"/reservations/{res_id}")
    except Exception as exc:
        return render(
            request,
            "new_booking.html",
            today=today(),
            check_in=check_in_date,
            check_out=check_out_date,
            error=str(exc),
            **booking_form_lists(),
        )


@app.post("/guests")
def create_guest(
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
    return go("/new")
