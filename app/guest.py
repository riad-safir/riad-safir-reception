from datetime import timedelta

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from . import db
from . import queries as q
from .web import (approval_code, booking_token_ok, booking_url, card_last4, clean_email, clean_id_doc,
                  clean_name, clean_place, deposit_for, go, join_phone, parse_amount, parse_stay,
                  public_error, render, save_payment, to_int, today, with_type_info)

router = APIRouter()
MAX_ID = 2**31 - 1  # biggest postgres INTEGER


def stay_nights(check_in, check_out):
    a, b = parse_stay(check_in, check_out, allow_past=True)
    return (b - a).days


def picked_rooms(room_ids, nights, counts=None):
    # counts come from the form as typed. a bad count is refused at checkout,
    # we never quietly change it
    rooms = []
    for i, room_id in enumerate(room_ids):
        row = db.one_row(q.ROOM_BY_ID, (room_id,)) if 0 < room_id <= MAX_ID else None
        if not row:
            continue
        item = with_type_info([row], nights)[0]
        if counts is None:
            item["people"] = min(2, item["max_occupancy"])
        else:
            item["people"] = to_int(counts[i]) if i < len(counts) else None
        rooms.append(item)
    return rooms


def check_counts(rooms):
    for room in rooms:
        people = room["people"]
        if people is None or people < 1:
            raise ValueError(f"Enter how many guests stay in room {room['room_no']}.")
        if people > room["max_occupancy"]:
            raise ValueError(f"Room {room['room_no']} sleeps at most {room['max_occupancy']} guests.")


def guest_for_checkout(conn, first, last, email, phone, nationality, city, doc):
    # a returning guest is the same person, so we reuse the row their ID number
    # points to (the number is UNIQUE). a different name on that number is refused
    if doc:
        row = conn.execute(q.GUEST_BY_DOC, (doc,)).fetchone()
        if row:
            if (row["first_name"].lower(), row["last_name"].lower()) != (first.lower(), last.lower()):
                raise ValueError("That ID or passport number is on file under another name. Please call us.")
            conn.execute(q.UPDATE_GUEST_CONTACT, (email, phone, nationality, city, row["guest_id"]))
            return row["guest_id"]
    return conn.execute(q.ADD_GUEST, (first, last, email, phone, nationality, city, doc)).fetchone()["guest_id"]


def spread_guests(rooms, guests):
    # fill each picked room up to its size until everyone has a bed
    left = guests
    for room in rooms:
        room["people"] = max(1, min(left, room["max_occupancy"]))
        left -= room["people"]
    return left <= 0


def checkout_page(request, check_in, check_out, rooms, nights, form=None, error=None, guests=None):
    total = sum(r["stay_total_mad"] for r in rooms)
    return render(request, "guest/checkout.html", today=today(), check_in=check_in,
                  check_out=check_out, rooms=rooms, nights=nights, total_mad=total,
                  deposit_mad=deposit_for(total), form=form or {}, error=error, guests=guests)


@router.get("/", response_class=HTMLResponse)
def guest_home(request: Request):
    t = today()
    types = with_type_info(db.all_rows(q.ROOM_TYPES))
    return render(request, "guest/home.html", today=t, check_in=str(t),
                  check_out=str(t + timedelta(days=1)), room_types=types,
                  lowest_rate=min((r["nightly_rate_mad"] for r in types), default=None))


@router.get("/rooms", response_class=HTMLResponse)
def guest_rooms(request: Request, check_in: str = "", check_out: str = "", guests: str = "2"):
    guests = max(1, min(to_int(guests, 2), 8))
    error, rooms, nights = None, [], 1
    try:
        parse_stay(check_in, check_out)
        nights = stay_nights(check_in, check_out)
        rows = db.all_rows(q.FREE_ROOMS, {"check_in": check_in, "check_out": check_out})
        rooms = with_type_info(rows, nights)
    except Exception as exc:
        error = public_error(exc)
    return render(request, "guest/rooms.html", today=today(), check_in=check_in,
                  check_out=check_out, guests=guests, nights=nights, rooms=rooms, error=error)


@router.get("/checkout", response_class=HTMLResponse)
def guest_checkout_get(request: Request):
    check_in = request.query_params.get("check_in")
    check_out = request.query_params.get("check_out")
    try:
        parse_stay(check_in, check_out)
    except ValueError:
        return go("/")

    room_ids = list(dict.fromkeys(to_int(v) for v in request.query_params.getlist("room_id")))
    nights = stay_nights(check_in, check_out)
    rooms = picked_rooms([i for i in room_ids if i is not None], nights)
    if not rooms or len(rooms) != len(room_ids):
        return go(f"/rooms?check_in={check_in}&check_out={check_out}")
    guests = to_int(request.query_params.get("guests"))
    error = None
    if guests and not spread_guests(rooms, guests):
        beds = sum(r["max_occupancy"] for r in rooms)
        error = f"These rooms sleep {beds} but you searched for {guests} guests. Go back and add a room."
    return checkout_page(request, check_in, check_out, rooms, nights, error=error, guests=guests)


@router.post("/checkout")
async def guest_checkout_post(request: Request):
    form = await request.form()
    check_in, check_out = str(form.get("check_in") or ""), str(form.get("check_out") or "")
    try:
        parse_stay(check_in, check_out)
    except ValueError:
        return go("/")

    nights = stay_nights(check_in, check_out)
    room_ids = [to_int(v) for v in form.getlist("room_ids")]
    counts = form.getlist("guest_counts")
    seen, picks = set(), []
    for i, room_id in enumerate(room_ids):
        if room_id is not None and room_id not in seen:
            seen.add(room_id)
            picks.append((room_id, counts[i] if i < len(counts) else None))
    rooms = picked_rooms([r for r, _ in picks], nights, [c for _, c in picks])
    if not rooms:
        return go(f"/rooms?check_in={check_in}&check_out={check_out}")
    keep = {k: str(v) for k, v in form.items() if k != "card_number"}  # never echo a card number back

    try:
        if None in room_ids or len(rooms) != len(picks) or len(counts) != len(room_ids):
            raise ValueError("Select a valid room and guest count for every room.")
        amount = parse_amount(form.get("amount_mad"), "the deposit amount in MAD")
        total = sum(r["stay_total_mad"] for r in rooms)
        if amount < deposit_for(total):
            raise ValueError(f"The deposit is at least {deposit_for(total)} MAD, 30% of the stay.")
        if amount > total:
            raise ValueError(f"The deposit cannot be more than the stay total of {total:,.2f} MAD.")
        first = clean_name(form.get("first_name"), "First name")
        last = clean_name(form.get("last_name"), "Last name")
        email = clean_email(form.get("email"))
        phone = join_phone(str(form.get("phone_country") or "+212"), str(form.get("phone_local") or ""))
        doc = clean_id_doc(str(form.get("id_doc_number") or ""))
        nationality = clean_place(form.get("nationality"), "Nationality", 40)
        city = clean_place(form.get("city"), "Home city", 60)
        check_counts(rooms)
        brand = form.get("card_brand")
        card = {"card_brand": brand, "card_last4": card_last4(form.get("card_number"), brand),
                "auth_code": approval_code()}

        # one transaction so a rule that says no at commit saves nothing
        with db.transaction() as conn:
            guest_id = guest_for_checkout(conn, first, last, email, phone, nationality, city, doc)
            res_id = conn.execute(q.ADD_BOOKING, (guest_id, check_in, check_out, "Website", None)).fetchone()["res_id"]
            for room in rooms:
                conn.execute(q.ADD_ROOM_LINE, (res_id, room["room_id"], room["people"]))
            save_payment(conn, res_id, amount, "CARD", card)
            conn.execute(q.SET_STATUS, ("confirmed", res_id))
        return go(booking_url(res_id))
    except Exception as exc:
        return checkout_page(request, check_in, check_out, rooms, nights, form=keep, error=public_error(exc))


@router.get("/find", response_class=HTMLResponse)
def guest_find_get(request: Request):
    return render(request, "guest/find.html", today=today())


@router.post("/find", response_class=HTMLResponse)
def guest_find_post(request: Request, res_id: str = Form(""), email: str = Form(""),
                    last_name: str = Form("")):
    form = {"res_id": res_id, "email": email, "last_name": last_name}
    row = None
    number = to_int(res_id)
    if number is not None and 0 < number <= MAX_ID:
        row = db.one_row(q.FIND_BOOKING, (number, email.strip(), last_name.strip()))
    if not row:
        return render(request, "guest/find.html", today=today(),
                      error="No booking matches that number, email and last name.", **form)
    return go(booking_url(row["res_id"]))


@router.get("/booking/{res_id}", response_class=HTMLResponse)
def guest_booking(request: Request, res_id: int):
    # signed token so nobody can open other bookings by changing the number
    if not 0 < res_id <= MAX_ID or not booking_token_ok(res_id, request.query_params.get("k")):
        return go("/find")
    booking = db.one_row(q.BOOKING, (res_id,))
    if not booking:
        return go("/")
    return render(request, "guest/done.html", today=today(), booking=booking,
                  rooms=db.all_rows(q.BOOKING_ROOMS, (res_id,)),
                  payments=db.all_rows(q.BOOKING_PAYMENTS, (res_id,)))
