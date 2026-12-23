# builds data.sql with a fixed seed so the file is the same every time
# stays around today use CURRENT_DATE so the arrivals and free room questions always have rows

import random
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING
from pathlib import Path

random.seed(3326)
D = Decimal

# room catalogue
TYPES = [
    # name, beds, max, balcony, description, rates for 2025-01-01, 2026-01-01, 2026-10-01
    ("Double Room", "1 double bed", 2, False,
     "Courtyard room with a shower room. The riad has four of them.", (650, 700, 760)),
    ("Twin Room", "2 single beds", 2, False,
     "Two single beds, good for friends or colleagues.", (650, 700, 760)),
    ("King Suite with Balcony", "1 king bed and a sofa bed for two", 4, True,
     "The largest room. Bathtub, sitting corner and a balcony over the patio.", (1900, 2100, 2300)),
    ("Single Room", "1 single bed", 1, False,
     "Small quiet room on the patio level.", (450, 480, 520)),
    ("Triple Room", "1 double bed and 1 single bed", 3, False,
     "Room for three around the courtyard.", (850, 900, 980)),
    ("Family Room", "1 double bed and 2 single beds", 4, False,
     "Two sleeping areas for a family with children.", (1100, 1200, 1300)),
    ("Junior Suite", "1 king bed and a sitting area", 2, False,
     "Bigger than a double, with a small salon.", (1250, 1350, 1450)),
    ("Terrace Room", "1 queen bed", 2, True,
     "Opens straight onto the roof terrace.", (900, 950, 1050)),
    ("Patio Room", "1 double bed", 2, False,
     "Ground floor room next to the plunge pool.", (750, 800, 860)),
    ("Riad Suite", "1 king bed and 1 sofa bed", 3, True,
     "Top floor suite with a private balcony and a view of the Atlas.", (1600, 1750, 1900)),
]
RATE_STARTS = [date(2025, 1, 1), date(2026, 1, 1), date(2026, 10, 1)]

ROOMS = [  # room_no, name, floor, type index (1 based)
    ("01", "Yasmine", 0, 9), ("02", "Nour", 0, 4),
    ("101", "Safran", 1, 1), ("102", "Ambre", 1, 1), ("103", "Zellige", 1, 2), ("104", "Atlas", 1, 2),
    ("201", "Tadelakt", 2, 1), ("202", "Majorelle", 2, 1), ("203", "Jasmin", 2, 5),
    ("204", "Argan", 2, 6), ("205", "Koutoubia", 2, 7),
    ("301", "Menara", 3, 8), ("302", "Agafay", 3, 3), ("303", "Ourika", 3, 10),
]


def rate(type_id, day):
    rates = TYPES[type_id - 1][5]
    value = None
    for start, r in zip(RATE_STARTS, rates):
        if start <= day:
            value = r
    return D(value)


# guests
MA_FIRST = ["Amine", "Salma", "Youssef", "Imane", "Mehdi", "Nour", "Hamza", "Aya", "Anas", "Kenza",
            "Ilyas", "Hajar", "Ayoub", "Meryem", "Reda", "Chaimae", "Bilal", "Dounia", "Zakaria", "Sofia",
            "Adil", "Ghita", "Rachid", "Lina", "Karim", "Asmaa", "Nabil", "Sanae", "Ismail", "Zineb",
            "Omar", "Fatima Zahra", "Othmane", "Khadija", "Hicham", "Houda", "Yassine", "Loubna", "Said",
            "Nadia", "Tarik", "Siham", "Mouad", "Wiam", "Abdelali", "Rim", "Driss", "Oumaima"]
MA_LAST = ["Bennani", "Berrada", "Alaoui", "Fassi Fihri", "Lahlou", "Amrani", "Benjelloun", "Chraibi",
           "El Mansouri", "Idrissi", "Benkirane", "Ziani", "Ouazzani", "El Fadili", "Lamrani", "Bouzidi",
           "Kettani", "El Alami", "Sbai", "Bennis", "Mernissi", "Cherkaoui", "Haddaoui", "Rami", "Mouline",
           "El Khattabi", "Azzouzi", "Tahiri", "Jebli", "Lazrak", "Tazi", "Slaoui", "Ait Ouahmane",
           "Bouchaib", "El Ghazi", "Naciri", "Skalli", "Belkadi", "Hilali", "Ouali", "Zemmouri", "Sqalli"]
FOREIGN_POOL = {  # nationality: (phone prefix, first names, last names)
    "French": ("+336", ["Camille", "Hugo", "Claire", "Louis", "Manon", "Julien", "Chloe", "Antoine", "Ines"],
               ["Lefebvre", "Moreau", "Dubois", "Laurent", "Garcia", "Roux", "Fontaine", "Mercier"]),
    "Spanish": ("+346", ["Lucia", "Javier", "Carmen", "Pablo", "Elena"], ["Navarro", "Ortega", "Ruiz", "Serrano"]),
    "British": ("+447", ["Emma", "Olivia", "James", "Harry"], ["Wilson", "Clarke", "Taylor", "Evans"]),
    "Belgian": ("+324", ["Thomas", "Samir", "Lotte"], ["Peeters", "El Ouardi", "Janssens"]),
    "Italian": ("+393", ["Giulia", "Marco", "Chiara"], ["Rossi", "Bianchi", "Greco"]),
    "German": ("+4917", ["Jonas", "Lena", "Felix"], ["Becker", "Schmidt", "Wagner"]),
    "Dutch": ("+316", ["Sanne", "Daan"], ["de Vries", "Bakker"]),
}
MAILS = ["gmail.com", "gmail.com", "gmail.com", "hotmail.com", "outlook.fr", "yahoo.fr"]


def digits(n):
    return "".join(random.choice("0123456789") for _ in range(n))


def slug(text):
    return text.lower().replace(" ", "").replace("'", "")


guests = []
seen_names = set()


def new_guest(first, last, nat, foreign, phone, doc):
    seen_names.add((first, last))
    guests.append(dict(first=first, last=last, nat=nat, foreign=foreign, phone=phone,
                       email=f"{slug(first)}.{slug(last)}{random.choice(['', '', digits(2)])}@{random.choice(MAILS)}",
                       doc=doc))


seen_names.add(("Amine", "Bennani"))
while len(guests) < 105:
    first, last = random.choice(MA_FIRST), random.choice(MA_LAST)
    if (first, last) in seen_names:
        continue
    cin = random.choice(["BE", "BK", "JB", "EE", "AB", "BJ", "JC", "D", "EB", "U", "WA"]) + digits(6)
    new_guest(first, last, "Moroccan", False, "+212" + random.choice("67") + digits(8), cin)
while len(guests) < 150:
    nat = random.choices(list(FOREIGN_POOL), weights=[10, 4, 3, 3, 2, 2, 2])[0]
    prefix, firsts, lasts = FOREIGN_POOL[nat]
    first, last = random.choice(firsts), random.choice(lasts)
    if (first, last) in seen_names:
        continue
    if nat == "French":
        doc = digits(2) + random.choice(["AV", "CF", "DK", "FR", "HB"]) + digits(5)
    elif nat == "Spanish":
        doc = "PA" + random.choice("ABCDE") + digits(6)
    elif nat == "British":
        doc = digits(9)
    else:
        doc = random.choice(["EH", "KL", "YA", "NW"]) + digits(7)
        if nat == "Belgian":
            doc = doc[:8]  # belgian passports are 2 letters and 6 digits
        elif nat == "German" and doc.startswith("E"):
            doc = "C" + doc[1:]  # german passports never use the letter E
    need = 12 - len(prefix) + (1 if prefix in ("+447", "+393", "+4917") else 0)
    new_guest(first, last, nat, True, prefix + digits(need), doc)

# Amine Bennani is the guest the report follows in question 2
guests[0].update(first="Amine", last="Bennani", email="amine.bennani@gmail.com")

# real life gaps: some walk-in and phone guests gave no email
# and one Booking.com guest only has the relay address
for i in (8, 21, 47):
    guests[i]["email"] = None
for i in (27, 51):
    guests[i]["doc"] = None
guests[108]["email"] = f"{slug(guests[108]['last'])}.{digits(6)}@guest.booking.com"

# home city for the police form on its own random stream so no other value shifts
CITIES = {
    "Moroccan": (["Casablanca"] * 6 + ["Rabat"] * 3 + ["Fes", "Fes", "Tangier", "Tangier", "Agadir",
                 "Meknes", "Oujda", "Kenitra", "Tetouan", "El Jadida", "Marrakech", "Safi", "Mohammedia"]),
    "French": ["Paris", "Paris", "Lyon", "Marseille", "Bordeaux", "Lille", "Toulouse", "Nantes"],
    "Spanish": ["Madrid", "Barcelona", "Seville", "Valencia"],
    "British": ["London", "London", "Manchester", "Bristol"],
    "Belgian": ["Brussels", "Antwerp", "Liege"],
    "Italian": ["Milan", "Rome", "Turin"],
    "German": ["Berlin", "Munich", "Hamburg"],
    "Dutch": ["Amsterdam", "Rotterdam"],
}
city_rng = random.Random(6)
for g in guests:
    g["city"] = city_rng.choice(CITIES[g["nat"]])
guests[0]["city"] = "Casablanca"
for i in (8, 47):          # the same walk-in guests who gave no email
    guests[i]["city"] = None

# bookings
busy = {}  # room_id to its list of (in, out) stays


def room_free(room_id, a, b):
    return all(not (x < b and y > a) for x, y in busy.get(room_id, []))


def take(room_id, a, b):
    busy.setdefault(room_id, []).append((a, b))


def room_type_of(room_id):
    return ROOMS[room_id - 1][3]


def rooms_of_type(t):
    return [i + 1 for i, r in enumerate(ROOMS) if r[3] == t]


REQUESTS = [None] * 9 + [
    "Late arrival, around 23:00", "Airport pickup from Menara airport",
    "Quiet room please, we have a baby", "Vegetarian breakfast", "Honeymoon, flowers in the room if possible",
    "Arriving by train from Casablanca", "Baby cot needed", "Early check-in if the room is ready",
]

bookings = []     # history: dict with fixed dates
payments = []     # (res_index, date_or_expr, amount, method, subtype tuple)
receipt_no = 1140
auth_seen = set()


def auth():
    while True:
        code = "".join(random.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
        if code not in auth_seen:
            auth_seen.add(code)
            return code


BANKS = ["Attijariwafa Bank", "Banque Populaire", "CIH Bank", "Bank of Africa", "Credit Agricole du Maroc",
         "Credit du Maroc", "Saham Bank", "Al Barid Bank"]
BANKS_EU = ["BNP Paribas", "Banco Santander", "ING Belgique", "Barclays", "Deutsche Bank"]
# a guest wires money from a bank in their own country
HOME_BANK = {"French": "BNP Paribas", "Spanish": "Banco Santander", "Belgian": "ING Belgique",
             "British": "Barclays", "German": "Deutsche Bank", "Italian": "Intesa Sanpaolo", "Dutch": "ING Bank"}
# moroccan banks roughly by how many customers they have
MA_BANK_WEIGHTS = [30, 25, 10, 12, 8, 5, 5, 5]
bank_rng = random.Random(8)
transfer_seen = set()


def transfer_ref(foreign):
    while True:
        ref = ("SEPA" if foreign else "VIR") + digits(8)
        if ref not in transfer_seen:
            transfer_seen.add(ref)
            return ref


def eur_rate():
    return D(random.choice(["10.75", "10.80", "10.85", "10.90"]))


def pay_plan(guest, channel, charge, booked, arrive, walk_in):
    # list of (date, amount, method, detail) that pays the stay off
    deposit = (charge * 30 / 100).quantize(D("1"), rounding=ROUND_CEILING)  # whole dirhams and never below 30%
    plan = []
    if walk_in:
        plan.append((arrive, charge, "CASH", None))
        return plan
    if channel in ("Website", "Booking.com"):
        dep_method = "CARD"
    else:
        dep_method = "TRANSFER"
    plan.append((booked + timedelta(days=random.choice([0, 0, 1])), deposit, dep_method, None))
    rest = charge - deposit
    roll = random.random()
    if roll < 0.55:
        method = "CASH"
    elif roll < 0.8:
        method = "CARD"
    else:
        method = "TRANSFER"
    plan.append((arrive, rest, method, None))
    return plan


start = date(2026, 6, 1)
end_history = date(2026, 12, 14)
channels = ["Website"] * 4 + ["Booking.com"] * 5 + ["Phone"] * 2 + ["Email"] * 2 + ["Walk-in"]
guest_cycle = list(range(len(guests)))
random.shuffle(guest_cycle)


def arrivals_on(day):
    # summer is quiet in Marrakech and autumn is busy
    mean = 0.6 if day.month in (6, 7, 8) else 1.0
    return sum(1 for _ in range(4) if random.random() < mean / 4)


day = start
while day < end_history:
    for _ in range(arrivals_on(day)):
        nights = random.choice([1, 2, 2, 3, 3, 3, 4, 4, 5, 7])
        arrive, leave = day, day + timedelta(days=nights)
        if leave > end_history:
            continue
        n_rooms = random.choices([1, 2, 3], weights=[80, 16, 4])[0]
        free = [rid for rid in range(1, len(ROOMS) + 1) if room_free(rid, arrive, leave)]
        if len(free) < n_rooms:
            continue
        chosen = random.sample(free, n_rooms)
        channel = random.choice(channels)
        walk_in = channel == "Walk-in"
        if guest_cycle and random.random() < 0.9:
            g = guest_cycle.pop()
        else:
            g = random.randrange(len(guests))
        booked = arrive if walk_in else arrive - timedelta(days=random.choice([2, 5, 9, 14, 21, 30, 45, 60]))
        lines = []
        for rid in chosen:
            t = room_type_of(rid)
            cap = TYPES[t - 1][2]
            people = cap if cap <= 2 and random.random() < 0.8 else random.randint(1, cap)
            lines.append((rid, people, rate(t, booked)))
            take(rid, arrive, leave)
        charge = sum(r for _, _, r in lines) * nights
        bookings.append(dict(guest=g, booked=booked, arrive=arrive, leave=leave, status="checked-out",
                             channel=channel, request=random.choice(REQUESTS), lines=lines,
                             plan=pay_plan(guests[g], channel, charge, booked, arrive, walk_in)))
    day += timedelta(days=1)

# a couple of old cancellations
for when, g, rid, ch in [(date(2026, 7, 18), 19, 13, "Booking.com"), (date(2026, 10, 9), 37, 10, "Website")]:
    booked = when - timedelta(days=25)
    t = room_type_of(rid)
    bookings.append(dict(guest=g, booked=booked, arrive=when, leave=when + timedelta(days=3),
                         status="cancelled", channel=ch, request=None,
                         lines=[(rid, 2, rate(t, booked))], plan=[]))
bookings.sort(key=lambda b: (b["arrive"], b["booked"]))

# around today with offsets in days from CURRENT_DATE
# the 2026-10-01 rates cover any booking date from October 2026 on
CURRENT = [
    # guest, booked, in, out, status, channel, request, [(room_no, people)], payments [(day, kind, share)]
    (0, -12, 0, 2, "confirmed", "Website", "Late arrival, around 23:00",
     [("101", 2), ("102", 2)], [(-12, "CARD", "deposit")]),
    (108, -30, 0, 4, "confirmed", "Booking.com", "Airport pickup from Menara airport",
     [("204", 4)], [(-30, "CARD", "deposit")]),
    (11, -5, 0, 1, "confirmed", "Phone", None,
     [("02", 1)], [(-4, "TRANSFER", "deposit")]),
    (111, -20, -2, 3, "checked-in", "Email", "Honeymoon, flowers in the room if possible",
     [("302", 2)], [(-19, "TRANSFER", "deposit"), (-2, "CASH_EUR", "rest")]),
    (6, -9, -1, 2, "checked-in", "Website", None,
     [("103", 2)], [(-9, "CARD", "deposit"), (-1, "CARD", "rest")]),
    (115, -15, 1, 5, "confirmed", "Booking.com", "Baby cot needed",
     [("203", 3)], [(-15, "CARD", "deposit")]),
    (16, -3, 2, 4, "confirmed", "Phone", None,
     [("201", 2), ("202", 1)], [(-2, "TRANSFER", "deposit")]),
    (121, -21, 6, 10, "confirmed", "Email", "Vegetarian breakfast",
     [("303", 3)], [(-20, "TRANSFER", "deposit"), (-6, "TRANSFER", "rest")]),
    (22, 0, 3, 5, "pending", "Website", None, [("301", 2)], []),       # live 15 minute hold
    (29, -1, 8, 11, "pending", "Phone", "Arriving by train from Casablanca", [("205", 2)], []),
    (3, -2, 14, 16, "pending", "Email", None, [("104", 1)], []),
    (25, -18, 5, 8, "cancelled", "Booking.com", None, [("01", 2)], []),
    (9, -6, 12, 13, "cancelled", "Phone", None, [("101", 2)], []),
]
ROOM_ID = {r[0]: i + 1 for i, r in enumerate(ROOMS)}

# email clean up on its own random stream so no other value shifts.
# french mail domains only for french speakers, uk addresses for the british
for g in guests:
    if g["email"] and g["nat"] not in ("Moroccan", "French", "Belgian"):
        g["email"] = g["email"].replace("outlook.fr", "outlook.com").replace("yahoo.fr", "yahoo.com")
    if g["email"] and g["nat"] == "British":
        g["email"] = g["email"].replace("hotmail.com", "hotmail.co.uk")
# booking.com hides the guest's own email behind a relay address, so a guest
# who only ever came through booking.com is known by that address
mail_rng = random.Random(9)
channels_of = {}
for b in bookings:
    channels_of.setdefault(b["guest"], set()).add(b["channel"])
for c in CURRENT:
    channels_of.setdefault(c[0], set()).add(c[5])
for gi, used in channels_of.items():
    g = guests[gi]
    if used == {"Booking.com"} and g["email"] and not g["email"].endswith("@guest.booking.com"):
        tag = "".join(mail_rng.choice("0123456789") for _ in range(6))
        g["email"] = f"{slug(g['first'])[:1]}{slug(g['last'])}.{tag}@guest.booking.com"
today_rate = {t: D(TYPES[t - 1][5][2]) for t in range(1, 11)}

# write the sql


def q(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, Decimal)):
        return str(v)
    if isinstance(v, date):
        return f"'{v.isoformat()}'"
    return "'" + str(v).replace("'", "''") + "'"


def rel(n):
    if n == 0:
        return "CURRENT_DATE"
    return f"CURRENT_DATE {'+' if n > 0 else '-'} {abs(n)}"


out = []
w = out.append
w("""-- =====================================================================
-- MyRiad sample data (run after schema.sql)
-- Riad Safir Marrakech, June to December 2026, plus bookings around today.
--
-- Guests, phone numbers, ID numbers and payment references are made up.
-- The real riad has seven rooms in three types. The brief asks for ten rows
-- in every main table, so we added seven rooms and seven room types that a
-- riad of this kind could have. Prices are in line with the riad's own.
--
-- Bookings around today use CURRENT_DATE, so the arrivals and free room
-- questions still have an answer on the day you run this file.
-- Everything runs in one transaction: the deferred rule checks in
-- schema.sql run once at COMMIT, after all rows are in.
-- =====================================================================

BEGIN;
SET search_path TO public;
""")

w("-- ---------- room types and their price history (R3, R6, R9) ----------")
w("INSERT INTO room_type (type_name, bed_config, max_occupancy, has_balcony, description) VALUES")
w(",\n".join(f"  ({q(t[0])}, {q(t[1])}, {t[2]}, {q(t[3])}, {q(t[4])})" for t in TYPES) + ";")
w("")
w("-- Three price periods: 2025, 2026, and the high season from October 2026")
w("INSERT INTO room_rate (room_type_id, rate_start_date, nightly_rate_mad) VALUES")
rows = []
for i, t in enumerate(TYPES, start=1):
    rows.append(", ".join(f"({i}, {q(s)}, {r}.00)" for s, r in zip(RATE_STARTS, t[5])))
w(",\n".join("  " + r for r in rows) + ";")
w("")
w("-- Floor 0 is the patio. Rooms 101 to 104, 201, 202 and 302 are the riad's real seven.")
w("INSERT INTO room (room_no, room_name, floor_level, room_type_id) VALUES")
w(",\n".join(f"  ({q(r[0])}, {q(r[1])}, {r[2]}, {r[3]})" for r in ROOMS) + ";")
w("")
w("-- ---------- guests (R1) ----------")
w("INSERT INTO guest (first_name, last_name, email, phone, nationality, city, id_doc_number) VALUES")
w(",\n".join(f"  ({q(g['first'])}, {q(g['last'])}, {q(g['email'])}, {q(g['phone'])}, {q(g['nat'])}, {q(g['city'])}, {q(g['doc'])})"
             for g in guests) + ";")
w("")

# reservations in one INSERT with history first so res_id follows this order
w("-- ---------- reservations (R1, R4, R10) ----------")
w("-- res_id 1 to %d are past stays. The rest are around today." % len(bookings))
w("INSERT INTO reservation (guest_id, booking_date, check_in_date, check_out_date, status, channel, special_requests) VALUES")
res_rows = []
for b in bookings:
    first_status = "confirmed" if b["status"] == "checked-out" else b["status"]
    res_rows.append(f"  ({b['guest'] + 1}, {q(b['booked'])}, {q(b['arrive'])}, {q(b['leave'])}, "
                    f"{q(first_status)}, {q(b['channel'])}, {q(b['request'])})")
w(",\n".join(res_rows) + ";")
w("")
first_current = len(bookings) + 1
w("-- Around today. The first pending one is a website booking still inside its 15 minute hold.")
w("INSERT INTO reservation (guest_id, booking_date, check_in_date, check_out_date, status, channel, special_requests, hold_until) VALUES")
cur_rows = []
for c in CURRENT:
    hold = "now() + INTERVAL '15 minutes'" if (c[4] == "pending" and c[5] == "Website") else "NULL"
    first_status = "confirmed" if c[4] == "checked-in" else c[4]
    cur_rows.append(f"  ({c[0] + 1}, {rel(c[1])}, {rel(c[2])}, {rel(c[3])}, {q(first_status)}, {q(c[5])}, {q(c[6])}, {hold})")
w(",\n".join(cur_rows) + ";")
w("")

w("-- ---------- rooms in each booking (R2, R6, R9) ----------")
w("-- agreed_rate_mad is the rate on the booking date. The trigger checks it.")
w("INSERT INTO room_reservation (res_id, room_id, num_guests, agreed_rate_mad) VALUES")
line_rows = []
for i, b in enumerate(bookings, start=1):
    for rid, people, r in b["lines"]:
        line_rows.append(f"  ({i}, {rid}, {people}, {r}.00)")
for j, c in enumerate(CURRENT):
    for room_no, people in c[7]:
        rid = ROOM_ID[room_no]
        line_rows.append(f"  ({first_current + j}, {rid}, {people}, {today_rate[room_type_of(rid)]}.00)")
w(",\n".join(line_rows) + ";")
w("")

# a stay cannot be inserted as checked-in or checked-out (R10), so it goes
# through the same steps as at the desk
in_house = [first_current + j for j, c in enumerate(CURRENT) if c[4] == "checked-in"]
w("-- ---------- the desk moves each stay on, one step at a time (R10) ----------")
w(f"UPDATE reservation SET status = 'checked-in'  WHERE res_id <= {len(bookings)} AND status = 'confirmed';")
w(f"UPDATE reservation SET status = 'checked-out' WHERE res_id <= {len(bookings)} AND status = 'checked-in';")
w(f"UPDATE reservation SET status = 'checked-in'  WHERE res_id IN ({', '.join(map(str, in_house))});")
w("")

# payments
pay_rows, card_rows, cash_rows, xfer_rows = [], [], [], []
pid = 0


def add_payment(res_id, day_sql, amount, method, nat, cash_eur=False):
    foreign = nat != "Moroccan"
    global pid, receipt_no
    pid += 1
    amount = amount.quantize(D("0.01"))
    pay_rows.append(f"  ({res_id}, {day_sql}, {amount}, {q(method)})")
    if method == "CARD":
        brand = random.choice(["Visa", "Visa", "Mastercard", "Mastercard", "CMI", "American Express"])
        if not foreign and random.random() < 0.5:
            brand = "CMI"
        if foreign and brand == "CMI":
            brand = "Visa"          # CMI cards are only issued by moroccan banks
        elif not foreign and brand == "American Express":
            brand = "Mastercard"    # few moroccans carry amex
        card_rows.append(f"  ({pid}, {q(brand)}, {q(digits(4))}, {q(auth())})")
    elif method == "CASH":
        receipt_no += 1
        if cash_eur:
            fx = eur_rate()
            eur = (amount / fx).quantize(D("1"), rounding=ROUND_CEILING)
            cash_rows.append(f"  ({pid}, 'EUR', {eur}.00, 'R-{receipt_no}')")
        else:
            cash_rows.append(f"  ({pid}, 'MAD', {amount}, 'R-{receipt_no}')")
    else:
        random.choice(BANKS_EU if foreign else BANKS)     # still drawn so the other values stay the same
        bank = HOME_BANK[nat] if foreign else bank_rng.choices(BANKS, weights=MA_BANK_WEIGHTS)[0]
        xfer_rows.append(f"  ({pid}, {q(bank)}, {q(transfer_ref(foreign))})")


for i, b in enumerate(bookings, start=1):
    foreign, nat = guests[b["guest"]]["foreign"], guests[b["guest"]]["nat"]
    for day, amount, method, _ in b["plan"]:
        eur = method == "CASH" and foreign and random.random() < 0.7
        add_payment(i, q(day), amount, method, nat, eur)

for j, c in enumerate(CURRENT):
    res_id = first_current + j
    nights = c[3] - c[2]
    charge = sum(today_rate[room_type_of(ROOM_ID[n])] for n, _ in c[7]) * nights
    deposit = (charge * 30 / 100).quantize(D("1"), rounding=ROUND_CEILING)
    nat = guests[c[0]]["nat"]
    for day, kind, share in c[8]:
        amount = deposit if share == "deposit" else charge - deposit
        if kind == "CASH_EUR":
            add_payment(res_id, rel(day), amount, "CASH", nat, True)
        else:
            add_payment(res_id, rel(day), amount, kind, nat)

w("-- ---------- payments (R7) and their kind (R8) ----------")
w("-- Usual pattern: a 30% deposit when booking (card online, transfer by phone")
w("-- or email), the rest at arrival. Walk-ins pay everything in cash.")
w("-- payment_id follows the order of this list.")
w("INSERT INTO payment (res_id, payment_date, amount_mad, payment_method) VALUES")
w(",\n".join(pay_rows) + ";")
w("")
w("INSERT INTO card_payment (payment_id, card_brand, card_last4, auth_code) VALUES")
w(",\n".join(card_rows) + ";")
w("")
w("-- European guests often pay the balance in euros. amount_mad is what the")
w("-- desk credits at the day's rate, amount_in_currency is the notes received.")
w("INSERT INTO cash_payment (payment_id, currency_code, amount_in_currency, receipt_no) VALUES")
w(",\n".join(cash_rows) + ";")
w("")
w("INSERT INTO transfer_payment (payment_id, bank_name, transfer_ref) VALUES")
w(",\n".join(xfer_rows) + ";")
w("")
w("COMMIT;")
w("")
w("""-- quick check: one row per table with its row count
SELECT 'guest' AS tbl, COUNT(*) FROM guest
UNION ALL SELECT 'room_type', COUNT(*) FROM room_type
UNION ALL SELECT 'room', COUNT(*) FROM room
UNION ALL SELECT 'room_rate', COUNT(*) FROM room_rate
UNION ALL SELECT 'reservation', COUNT(*) FROM reservation
UNION ALL SELECT 'room_reservation', COUNT(*) FROM room_reservation
UNION ALL SELECT 'payment', COUNT(*) FROM payment
UNION ALL SELECT 'card_payment', COUNT(*) FROM card_payment
UNION ALL SELECT 'cash_payment', COUNT(*) FROM cash_payment
UNION ALL SELECT 'transfer_payment', COUNT(*) FROM transfer_payment;
""")

Path(__file__).resolve().parents[1].joinpath("data.sql").write_text("\n".join(out))
print("bookings", len(bookings), "current", len(CURRENT), "payments", pid,
      "card", len(card_rows), "cash", len(cash_rows), "transfer", len(xfer_rows), "guests", len(guests))
