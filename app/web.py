import hashlib
import hmac
import logging
import os
import re
import secrets
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request
from starlette.status import HTTP_303_SEE_OTHER

from . import db
from . import queries as q
from .property import PROPERTY, room_type_meta

log = logging.getLogger("myriad")

BASE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE / "templates"))
ROOM_SLOTS = 4
LOCAL_TZ = ZoneInfo("Africa/Casablanca")
EUR_RATE_RANGE = (Decimal("9"), Decimal("13"))  # dirhams per euro we accept at the desk

# keep these in sync with the CHECK lists in schema.sql
CARD_BRANDS = ["Visa", "Mastercard", "CMI", "American Express"]
CHANNELS = ["Phone", "Email", "Walk-in", "Booking.com", "Website"]
BANKS = ["Attijariwafa Bank", "Banque Populaire", "CIH Bank", "Bank of Africa", "Credit Agricole du Maroc",
         "Credit du Maroc", "Saham Bank", "Al Barid Bank", "BNP Paribas", "Banco Santander", "ING Belgique",
         "ING Bank", "Barclays", "Deutsche Bank", "Intesa Sanpaolo"]
PHONE_COUNTRIES = [
    ("+212", "Morocco"), ("+33", "France"), ("+34", "Spain"), ("+44", "United Kingdom"),
    ("+49", "Germany"), ("+39", "Italy"), ("+351", "Portugal"), ("+31", "Netherlands"),
    ("+32", "Belgium"), ("+41", "Switzerland"), ("+1", "United States / Canada"),
    ("+971", "United Arab Emirates"), ("+966", "Saudi Arabia"),
]

# signs the desk cookie, the guest booking links and the desk messages.
# set MYRIAD_SECRET in production. without it every restart and every worker
# gets its own secret and logs the desk out
SECRET = os.environ.get("MYRIAD_SECRET") or ""
if not SECRET:
    log.warning("MYRIAD_SECRET is not set, using a random one for this process")
    SECRET = secrets.token_hex(32)


def sign(value: str) -> str:
    return hmac.new(SECRET.encode(), value.encode(), hashlib.sha256).hexdigest()


def booking_token(res_id) -> str:
    return sign(f"booking:{int(res_id)}")[:32]


def booking_token_ok(res_id, token) -> bool:
    return bool(token) and hmac.compare_digest(booking_token(res_id).encode(), token.encode())


def booking_url(res_id) -> str:
    return f"/booking/{int(res_id)}?k={booking_token(res_id)}"


def message_sig(text) -> str:
    # an error shown after a redirect must come from us, not from a link someone sent
    return sign(f"msg:{text}")[:16]


def message_ok(text, sig) -> bool:
    return bool(text) and bool(sig) and hmac.compare_digest(message_sig(text).encode(), sig.encode())


def money(value):
    if value is None or value == "":
        return ""
    amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{amount:,.2f}"


def as_date(value):
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None  # a bad date in the url just shows blank


def pretty_date(value):
    d = as_date(value)
    return f"{d.day} {d.strftime('%b %Y')}" if d else ""


def stay_span(check_in, check_out=None):
    a, b = as_date(check_in), as_date(check_out)
    if not a:
        return ""
    if not b:
        return pretty_date(a)
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day} to {b.day} {a.strftime('%b %Y')}"
    if a.year == b.year:
        return f"{a.day} {a.strftime('%b')} to {b.day} {b.strftime('%b %Y')}"
    return f"{pretty_date(a)} to {pretty_date(b)}"


def hold_time(value):
    if not isinstance(value, datetime):
        return ""
    return value.astimezone(LOCAL_TZ).strftime("%H:%M")


templates.env.filters["money"] = money
templates.env.filters["pretty_date"] = pretty_date
templates.env.filters["stay_span"] = stay_span
templates.env.filters["hold_time"] = hold_time


def deposit_for(total) -> Decimal:
    # same 30% rounded up to the centime as the reservation_balance view
    return (Decimal(str(total)) * 30 / 100).quantize(Decimal("0.01"), rounding=ROUND_CEILING)


# form cleaning for nicer messages since the database checks it all again

NAME_RE = r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ' \-]*"


def clean_name(value, label="Name"):
    text = (value or "").strip()
    if not text:
        raise ValueError(f"{label} is required.")
    if len(text) > 80 or not re.fullmatch(NAME_RE, text):
        raise ValueError(f"{label} must use letters only.")
    return text


def clean_email(value, required=True):
    text = (value or "").strip().lower()
    if not text:
        if required:
            raise ValueError("Enter a valid email address.")
        return None
    if len(text) > 254 or not re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", text):
        raise ValueError("Enter a valid email address.")
    return text


def join_phone(country_code, local, required=True):
    digits = re.sub(r"\D", "", local or "").lstrip("0")
    if not digits:
        if required:
            raise ValueError("Enter a valid phone number.")
        return None
    if country_code not in {code for code, _ in PHONE_COUNTRIES}:
        raise ValueError("Pick a country code.")
    if not 6 <= len(digits) <= 12:
        raise ValueError("Enter a valid phone number.")
    return f"{country_code}{digits}"


def clean_place(value, label, longest):
    # nationality or home city, optional, letters and spaces only
    text = re.sub(r"\s+", " ", (value or "").strip())
    if not text:
        return None
    if len(text) > longest or not re.fullmatch(NAME_RE, text):
        raise ValueError(f"{label} must use letters only.")
    return text


def clean_id_doc(value):
    text = re.sub(r"[\s-]", "", value or "").upper()
    if not text:
        return None
    if not re.fullmatch(r"[A-Z0-9]{5,20}", text):
        raise ValueError("ID or passport number: 5 to 20 letters or digits.")
    return text


# first digits of each card network. CMI cards run on visa or mastercard numbers
CARD_PREFIX = {"Visa": r"4", "Mastercard": r"5[1-5]|2[2-7]", "American Express": r"3[47]", "CMI": r"[245]"}


def card_last4(number, brand=None):
    # demo checkout so we check the number and keep only the last 4 digits
    digits = re.sub(r"[\s-]", "", number or "")
    if not re.fullmatch(r"[0-9]{13,19}", digits):
        raise ValueError("Enter the card number, 13 to 19 digits.")
    if brand not in CARD_PREFIX:
        raise ValueError("Pick a card brand.")
    if not re.match(CARD_PREFIX[brand], digits):
        raise ValueError(f"That number is not a {brand} card. Check the brand.")
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    if total % 10:
        raise ValueError("That card number is not valid. Check the digits.")
    return digits[-4:]


def approval_code():
    # stands in for the code a real card gateway sends back
    return "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))


MAX_ONLINE_NIGHTS = 30
BOOKING_WINDOW_DAYS = 730


def parse_date(value, label="a date"):
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        raise ValueError(f"Enter {label} as a real date.")


def parse_stay(check_in, check_out, allow_past=False):
    try:
        a, b = date.fromisoformat(str(check_in)), date.fromisoformat(str(check_out))
    except ValueError:
        raise ValueError("Pick a check-in and a check-out date.")
    if b <= a:
        raise ValueError("Check-out must be after check-in.")
    if not allow_past:
        # the online limits. the desk can take longer stays by hand
        t = today()
        if a < t:
            raise ValueError("Check-in cannot be in the past.")
        if (a - t).days > BOOKING_WINDOW_DAYS:
            raise ValueError("We take bookings up to two years ahead.")
        if (b - a).days > MAX_ONLINE_NIGHTS:
            raise ValueError(f"Online stays are up to {MAX_ONLINE_NIGHTS} nights. Call us for longer ones.")
    return a, b


def parse_amount(value, label="the amount in MAD"):
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, AttributeError):
        raise ValueError(f"Enter {label}.")
    if not amount.is_finite():  # Decimal happily takes 'NaN' and 'Infinity'
        raise ValueError(f"Enter {label}.")
    parts = amount.as_tuple()
    extra_places = -parts.exponent - 2
    if extra_places > 0 and any(parts.digits[-extra_places:]):
        raise ValueError(f"Enter {label} to the nearest centime.")
    return amount


def to_int(value, default=None):
    # plain ascii digits only, so '²' or '٣' never reach int() or postgres
    text = str(value if value is not None else "").strip()
    if not re.fullmatch(r"-?[0-9]{1,18}", text):
        return default
    return int(text)


# constraint names from schema.sql that read better as a plain sentence
FRIENDLY = {
    "guest_email_check": "Enter a valid email address.",
    "guest_phone_check": "Enter a valid phone number with its country code.",
    "guest_id_doc_number_check": "ID or passport number: 5 to 20 letters or digits.",
    "card_payment_card_last4_check": "Card last 4 digits must be exactly 4 numbers.",
    "card_payment_auth_code_check": "The authorisation code is 6 to 12 capital letters or digits.",
    "cash_payment_receipt_no_key": "That receipt number is already used.",
    "cash_payment_receipt_no_check": "Enter the receipt number.",
    "transfer_payment_transfer_ref_check": "Enter the bank reference.",
    "transfer_payment_bank_name_transfer_ref_key": "That bank reference is already recorded.",
    "guest_id_doc_number_key": "That ID or passport number already belongs to another guest.",
}

# postgres data errors (sqlstate class 22) in words a receptionist understands
DATA_ERRORS = {
    "22001": "One of the values is too long.",
    "22003": "One of the numbers is too large.",
    "22007": "Enter a real date.",
    "22008": "Enter a real date.",
    "22P02": "One of the values is not in the right format.",
}


def public_error(exc):
    if exc is None:
        return None
    if isinstance(exc, psycopg.Error) and exc.diag.message_primary:
        name = exc.diag.constraint_name
        if name in FRIENDLY:
            return FRIENDLY[name]
        message = exc.diag.message_primary
        state = exc.sqlstate or ""
        # sqlstate 23xxx is a broken constraint so we show postgres's own words
        if state.startswith("23"):
            return f"Refused by the database: {message}"
        if state.startswith("22"):
            return DATA_ERRORS.get(state, "One of the values is not valid.")
        if state == "P0001":
            return message  # RAISE EXCEPTION in our triggers, already written for people
        log.warning("database refused: %s %s", state, message)
        return "The database refused this. Please check the values."
    if isinstance(exc, ValueError):
        return str(exc)
    log.exception("unexpected error", exc_info=exc)
    return "Something went wrong. Please try again."


def save_payment(conn, res_id, amount_mad, method, form):
    # payment row plus its one subtype row (R7 R8) inside the caller's transaction
    method = (method or "").upper()
    if method not in ("CARD", "CASH", "TRANSFER"):
        raise ValueError("Pick card, cash or transfer.")
    payment_id = conn.execute(q.ADD_PAYMENT, (res_id, amount_mad, method)).fetchone()["payment_id"]

    if method == "CARD":
        brand = form.get("card_brand")
        last4 = (form.get("card_last4") or "").strip()
        auth = (form.get("auth_code") or "").strip().upper()
        if brand not in CARD_BRANDS:
            raise ValueError("Pick a card brand.")
        if not re.fullmatch(r"[0-9]{4}", last4):
            raise ValueError("Card last 4 digits must be exactly 4 numbers.")
        if not re.fullmatch(r"[A-Z0-9]{6,12}", auth):
            raise ValueError("The authorisation code is 6 to 12 capital letters or digits.")
        if conn.execute(q.CARD_RECEIPT_EXISTS, (res_id, brand, last4, auth)).fetchone():
            raise ValueError("This card authorization is already recorded for this booking.")
        conn.execute(q.ADD_CARD, (payment_id, brand, last4, auth))
    elif method == "CASH":
        currency = (form.get("currency_code") or "MAD").upper()
        received = form.get("amount_in_currency") or None
        receipt = (form.get("receipt_no") or "").strip()
        if not receipt:
            raise ValueError("Enter the receipt number.")
        if currency == "MAD":
            received = amount_mad  # dirhams in hand are the dirhams booked
        elif received is None:
            raise ValueError("For euro cash, enter the euros received.")
        else:
            received = parse_amount(received, "the euros received")
            # a typo like 1 euro for 1,000 dirhams gets caught here
            if received <= 0 or not EUR_RATE_RANGE[0] <= amount_mad / received <= EUR_RATE_RANGE[1]:
                raise ValueError(f"That is {amount_mad / received:,.2f} MAD per euro. Check both amounts.")
        conn.execute(q.ADD_CASH, (payment_id, currency, received, receipt))
    else:
        bank = form.get("bank_name")
        ref = (form.get("transfer_ref") or "").strip().upper()
        if bank not in BANKS:
            raise ValueError("Pick the bank.")
        if not ref:
            raise ValueError("Enter the bank reference.")
        conn.execute(q.ADD_TRANSFER, (payment_id, bank, ref))
    return payment_id


def today():
    # the database's date so the app and the rules always agree
    return db.one_row("SELECT CURRENT_DATE AS today")["today"]


def go(path):
    return RedirectResponse(path, status_code=HTTP_303_SEE_OTHER)


def with_type_info(rows, nights=1):
    out = []
    for row in rows:
        item = dict(row)
        item.update(room_type_meta(item.get("type_name") or "", item))
        rate = Decimal(str(item.get("nightly_rate_mad") or 0))
        item["stay_total_mad"] = rate * max(nights, 1)
        out.append(item)
    return out


def render(request: Request, name, **context):
    context.setdefault("error", None)
    context.setdefault("room_slots", ROOM_SLOTS)
    context.setdefault("selected_room_ids", [])
    context.setdefault("property", PROPERTY)
    context.setdefault("form", {})
    context.setdefault("phone_countries", PHONE_COUNTRIES)
    context.setdefault("card_brands", CARD_BRANDS)
    context.setdefault("banks", BANKS)
    context.setdefault("channels", CHANNELS)
    return templates.TemplateResponse(request=request, name=name, context=context)
