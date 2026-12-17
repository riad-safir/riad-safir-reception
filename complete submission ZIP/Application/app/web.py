import hashlib
import hmac
import math
import os
import re
import secrets
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request
from starlette.status import HTTP_303_SEE_OTHER

from . import db
from .property import PROPERTY, room_photo, room_type_meta

BASE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE / "templates"))
ROOM_SLOTS = 4
BUSINESS_TZ = ZoneInfo("Africa/Casablanca")

# This key signs the host cookie and the guest booking links
# Set MYRIAD_SECRET so they still work after a restart
SECRET = os.environ.get("MYRIAD_SECRET") or secrets.token_hex(32)


def sign(value: str) -> str:
    key = SECRET.encode()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def signed_ok(value: str, token: str | None) -> bool:
    if not token:
        return False
    return hmac.compare_digest(sign(value), token)


def booking_token(res_id) -> str:
    return sign(f"booking:{int(res_id)}")[:32]


def booking_token_ok(res_id, token: str | None) -> bool:
    if not token:
        return False
    return hmac.compare_digest(booking_token(res_id), token)


def booking_url(res_id) -> str:
    return f"/booking/{int(res_id)}?k={booking_token(res_id)}"


PHONE_COUNTRIES = [
    ("+212", "Morocco"),
    ("+33", "France"),
    ("+34", "Spain"),
    ("+44", "United Kingdom"),
    ("+49", "Germany"),
    ("+39", "Italy"),
    ("+351", "Portugal"),
    ("+31", "Netherlands"),
    ("+32", "Belgium"),
    ("+41", "Switzerland"),
    ("+1", "United States / Canada"),
    ("+971", "United Arab Emirates"),
    ("+966", "Saudi Arabia"),
]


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


def clean_name(value: str, label: str = "Name") -> str:
    text = (value or "").strip()
    if not text:
        raise ValueError(f"{label} is required")
    if len(text) > 80:
        raise ValueError(f"{label} is too long")
    if not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ' \-]*", text):
        raise ValueError(f"{label} must use letters only")
    return text


def clean_email(value: str, *, required: bool = True) -> str | None:
    text = (value or "").strip()
    if not text:
        if required:
            raise ValueError("Enter a valid email address")
        return None
    if len(text) > 254:
        raise ValueError("Email is too long")
    if not re.fullmatch(
        r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}",
        text,
    ):
        raise ValueError("Enter a valid email address")
    return text.lower()


def join_phone(country_code: str, local: str, *, required: bool = True) -> str | None:
    code = (country_code or "").strip()
    local_text = (local or "").strip()
    if not local_text:
        if required:
            raise ValueError("Enter a valid phone number")
        return None
    allowed = {item[0] for item in PHONE_COUNTRIES}
    if code not in allowed:
        raise ValueError("Pick a country code")
    digits = re.sub(r"\D", "", local_text)
    if digits.startswith("0"):
        digits = digits.lstrip("0")
    if len(digits) < 6 or len(digits) > 12:
        raise ValueError("Enter a valid phone number")
    return f"{code}{digits}"


def clean_phone(value: str, *, required: bool = True) -> str | None:
    text = (value or "").strip()
    if not text:
        if required:
            raise ValueError("Enter a valid phone number")
        return None
    digits = re.sub(r"\D", "", text)
    if not text.startswith("+") or len(digits) < 8 or len(digits) > 15:
        raise ValueError("Enter a valid phone number")
    return text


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
    if "valid email" in lower or "email is too long" in lower or "guest_email_format" in lower:
        return "Enter a valid email address"
    if "valid phone" in lower or "country code" in lower or "guest_phone_format" in lower:
        return "Enter a valid phone number with the country code"
    if "must use letters only" in lower or "is required" in lower or "is too long" in lower:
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


def hold_time(value):
    if not isinstance(value, datetime):
        return ""
    if value.tzinfo is not None:
        value = value.astimezone(BUSINESS_TZ)
    return value.strftime("%H:%M")


templates.env.filters["hold_time"] = hold_time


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
    context.setdefault("phone_countries", PHONE_COUNTRIES)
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
