import os
from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from . import db
from .web import (
    booking_form_lists,
    clean_email,
    clean_id_doc,
    clean_name,
    join_phone,
    go,
    picked_rooms,
    public_error,
    render,
    sign,
    signed_ok,
    today,
)

router = APIRouter(prefix="/host")

HOST_PIN = os.environ.get("HOST_PIN", "safir")
HOST_COOKIE = "myriad_host"


def host_cookie_value() -> str:
    return sign(f"host:{HOST_PIN}")


def is_host(request: Request) -> bool:
    cookie = request.cookies.get(HOST_COOKIE)
    return signed_ok(f"host:{HOST_PIN}", cookie)


@router.get("/login", response_class=HTMLResponse)
def host_login_get(request: Request):
    if is_host(request):
        return go("/host")
    return render(request, "host/login.html", today=today())


@router.post("/login")
def host_login_post(request: Request, pin: str = Form(...)):
    if pin.strip() != HOST_PIN:
        return render(
            request,
            "host/login.html",
            today=today(),
            error="Wrong desk code",
        )
    response = go("/host")
    response.set_cookie(
        HOST_COOKIE,
        host_cookie_value(),
        httponly=True,
        samesite="lax",
    )
    return response


@router.post("/logout")
def host_logout():
    response = go("/host/login")
    response.delete_cookie(HOST_COOKIE)
    return response


@router.get("", response_class=HTMLResponse)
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


@router.get("/availability", response_class=HTMLResponse)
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


@router.post("/availability", response_class=HTMLResponse)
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


@router.get("/reservations", response_class=HTMLResponse)
def host_reservations(request: Request):
    return render(
        request,
        "host/reservations.html",
        today=today(),
        rows=db.fetch_all("SELECT * FROM reservation_summary ORDER BY res_id"),
    )


@router.get("/reservations/{res_id}", response_class=HTMLResponse)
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


@router.post("/reservations/{res_id}/payments")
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


@router.post("/reservations/{res_id}/status")
def host_change_status(res_id: int, status: str = Form(...)):
    try:
        db.execute("SELECT set_reservation_status(%s, %s)", (res_id, status))
        return go(f"/host/reservations/{res_id}")
    except Exception as exc:
        return go(f"/host/reservations/{res_id}?error={quote(public_error(exc))}")


@router.get("/arrivals", response_class=HTMLResponse)
def host_arrivals(request: Request):
    return render(
        request,
        "host/arrivals.html",
        today=today(),
        rows=db.fetch_all("SELECT * FROM expected_arrivals()"),
    )


@router.get("/new", response_class=HTMLResponse)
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


@router.post("/new")
async def host_new_post(request: Request):
    form = await request.form()
    check_in_date = str(form["check_in_date"])
    check_out_date = str(form["check_out_date"])
    channel = str(form.get("channel") or "Direct")
    room_ids = [str(v) for v in form.getlist("room_ids")]
    guest_counts = [str(v) for v in form.getlist("guest_counts")]
    rooms = []

    try:
        picked_guest = str(form.get("guest_id") or "").strip()
        if not picked_guest.isdigit():
            raise ValueError("Pick a guest first")

        guest_id = int(picked_guest)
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
            selected_room_ids=rooms,
            error=public_error(exc),
            **booking_form_lists(),
        )


@router.post("/guests")
def host_create_guest(
    request: Request,
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(""),
    phone_country: str = Form("+212"),
    phone_local: str = Form(""),
    nationality: str = Form(""),
    id_doc_number: str = Form(""),
):
    try:
        first = clean_name(first_name, "First name")
        last = clean_name(last_name, "Last name")
        mail = clean_email(email, required=False)
        tel = join_phone(phone_country, phone_local, required=False)
        doc = clean_id_doc(id_doc_number) if id_doc_number.strip() else None
        db.add_guest(
            first,
            last,
            mail,
            tel,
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
