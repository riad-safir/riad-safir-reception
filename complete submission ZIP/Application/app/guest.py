from datetime import timedelta

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from . import db
from .web import (
    booking_token_ok,
    booking_url,
    clean_email,
    clean_id_doc,
    clean_name,
    join_phone,
    deposit_required_mad,
    go,
    load_guest_rooms,
    load_room_types,
    money,
    nights_between,
    picked_rooms,
    public_error,
    render,
    today,
    with_room_photos,
)

router = APIRouter()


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


@router.get("/", response_class=HTMLResponse)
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


@router.get("/rooms", response_class=HTMLResponse)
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


@router.get("/checkout", response_class=HTMLResponse)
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


@router.post("/checkout")
async def guest_checkout_post(request: Request):
    form = await request.form()
    check_in = str(form["check_in"])
    check_out = str(form["check_out"])
    first_name = str(form["first_name"])
    last_name = str(form["last_name"])
    email = str(form["email"])
    phone_country = str(form.get("phone_country") or "+212")
    phone_local = str(form.get("phone_local") or "")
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
        "phone_country": phone_country,
        "phone_local": phone_local,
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
        first = clean_name(first_name, "First name")
        last = clean_name(last_name, "Last name")
        mail = clean_email(email)
        tel = join_phone(phone_country, phone_local)
        doc = clean_id_doc(id_doc_number)
        counts = [int(r["people"]) for r in rooms]
        ids = [int(r["room_id"]) for r in rooms]

        with db.get_conn() as conn:
            guest_id = db.add_guest(
                first,
                last,
                mail,
                tel,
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
        return go(booking_url(res_id))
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


@router.get("/done/{res_id}", response_class=HTMLResponse)
def guest_done(request: Request, res_id: int):
    key = request.query_params.get("k")

    if not booking_token_ok(res_id, key):
        return go("/find")

    return go(booking_url(res_id))


@router.get("/find", response_class=HTMLResponse)
def guest_find_get(request: Request):
    return render(request, "guest/find.html", today=today())


@router.post("/find", response_class=HTMLResponse)
def guest_find_post(
    request: Request,
    res_id: str = Form(...),
    email: str = Form(...),
    last_name: str = Form(...),
):
    form = {"res_id": res_id, "email": email, "last_name": last_name}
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
    try:
        mail = clean_email(email)
        last = clean_name(last_name, "Last name")
    except ValueError as exc:
        return render(
            request,
            "guest/find.html",
            today=today(),
            error=public_error(exc),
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
        (booking_id, mail, last),
    )
    if not row:
        return render(
            request,
            "guest/find.html",
            today=today(),
            error="No booking matches that number email and last name.",
            res_id=str(booking_id),
            email=mail,
            last_name=last,
        )
    return go(booking_url(row["res_id"]))


@router.get("/booking/{res_id}", response_class=HTMLResponse)
def guest_booking(request: Request, res_id: int):
    key = request.query_params.get("k")

    if not booking_token_ok(res_id, key):
        return go("/find")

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
