from urllib.parse import quote

PROPERTY = {
    "name": "Riad Safir",
    "address": "141 Derb Aghrab, Bab Aylan, Medina",
    "city": "Marrakech",
    "distance": "15 min walk to Jemaa el-Fna",
    "phone": "+212 80 85 23 247",
    "email": "reservation@riad-safir.com",
    "blurb": "Rooms around a courtyard, a plunge pool, a hammam and a roof terrace. Breakfast included.",
    "gallery": [
        {"src": "/static/img/riad-gallery.jpg", "alt": "Courtyard gallery", "label": "Courtyard"},
        {"src": "/static/img/riad-hammam.jpg", "alt": "Moroccan hammam", "label": "Hammam"},
        {"src": "/static/img/riad-room.jpg", "alt": "Double room", "label": "Double"},
        {"src": "/static/img/riad-suite.jpg", "alt": "King suite", "label": "Suite"},
        {"src": "/static/img/riad-suite2.jpg", "alt": "Suite beds", "label": "Suite"},
        {"src": "/static/img/riad-terrace.jpg", "alt": "Ensuite bath", "label": "Bath"},
        {"src": "/static/img/riad-lounge.jpg", "alt": "Room detail", "label": "Room"},
        {"src": "/static/img/riad-courtyard.jpg", "alt": "Lit arch room", "label": "Room"},
        {"src": "/static/img/morocco/jemaa.jpg", "alt": "Jemaa el-Fna", "label": "Jemaa"},
        {"src": "/static/img/morocco/souk.jpg", "alt": "Souk", "label": "Souk"},
        {"src": "/static/img/morocco/alleys.jpg", "alt": "Medina alleys", "label": "Alleys"},
        {"src": "/static/img/morocco/kasbah.jpg", "alt": "Kasbah", "label": "Kasbah"},
    ],
}

ROOM_PHOTOS = {
    "Double Room": "/static/img/riad-room.jpg",
    "Twin Room": "/static/img/riad-suite.jpg",
    "King Suite with Balcony": "/static/img/riad-suite2.jpg",
    "Single Room": "/static/img/riad-courtyard.jpg",
    "Triple Room": "/static/img/riad-suite.jpg",
    "Family Room": "/static/img/riad-suite2.jpg",
    "Junior Suite": "/static/img/riad-pool.jpg",
    "Terrace Room": "/static/img/riad-lounge.jpg",
    "Patio Room": "/static/img/riad-lounge.jpg",
    "Riad Suite": "/static/img/riad-pool.jpg",
}

ROOM_TYPES = {
    "Double Room": {
        "slug": "double",
        "label": "Double Room",
        "blurb": "Quiet courtyard room for a short stay.",
        "detail": [
            "Faces the inner courtyard, so it stays calm even when the medina is busy outside. One double bed, a small desk, and an ensuite shower. Enough for a short stay without taking a big suite.",
            "The room is compact on purpose. You get a place to sleep, hang clothes, and shower before heading out. No balcony and no separate sitting area. If you want space to linger, take the king suite instead.",
            "Windows open onto the courtyard, not the street, so mornings are quieter and the A/C does not fight the heat as hard. Towels and basic toiletries are in the bathroom. Breakfast is included with the house, same table as every other room.",
        ],
        "notes": [
            "Best for one or two nights when you are mostly out during the day",
            "Ensuite shower only, no bathtub",
            "Courtyard view, not facing the street",
            "Same breakfast and house access as the suite",
        ],
        "feats": [
            ("bed", "Double bed"),
            ("desk", "Desk"),
            ("shower", "Private shower"),
            ("ac", "A/C"),
        ],
        "photos": [
            {"src": "/static/img/riad-room.jpg", "label": "Room"},
            {"src": "/static/img/riad-lounge.jpg", "label": "Detail"},
            {"src": "/static/img/riad-courtyard.jpg", "label": "Courtyard"},
            {"src": "/static/img/riad-gallery.jpg", "label": "House"},
        ],
    },
    "King Suite with Balcony": {
        "slug": "king-suite",
        "label": "King Suite with Balcony",
        "blurb": "More space, a full bath, and a private balcony.",
        "detail": [
            "Worth the upgrade when you want room to sit, unpack, and stay in a bit. King bed, a real bathtub (not only a shower), a small sitting corner, and a private balcony over the riad.",
            "The balcony is the main reason people pick this. Morning coffee upstairs, or a quiet evening without going down to the courtyard. Inside you get a proper bath and enough floor space that two bags do not take over the whole room.",
            "It sleeps up to four. The king bed takes two and the sofa bed in the sitting corner opens for two more, so it also works for a small family. You still share breakfast, the pool, hammam booking, and the roof terrace with the rest of the house.",
        ],
        "notes": [
            "Private balcony over the riad",
            "Full bath with tub, not shower only",
            "Sitting corner for unpacking or reading",
            "Same breakfast, pool, and roof terrace as other rooms",
        ],
        "feats": [
            ("bed", "King bed"),
            ("bath", "Full bath"),
            ("balcony", "Private balcony"),
            ("sofa", "Sofa bed for two"),
            ("ac", "A/C"),
        ],
        "photos": [
            {"src": "/static/img/riad-suite2.jpg", "label": "Suite"},
            {"src": "/static/img/riad-suite.jpg", "label": "Beds"},
            {"src": "/static/img/riad-terrace.jpg", "label": "Terrace"},
            {"src": "/static/img/riad-lounge.jpg", "label": "Detail"},
            {"src": "/static/img/riad-gallery.jpg", "label": "House"},
        ],
    },
}

DEFAULT_ROOM_PHOTO = "/static/img/riad-suite2.jpg"


def room_photo(type_name):
    return ROOM_PHOTOS.get(type_name, DEFAULT_ROOM_PHOTO)


def room_type_meta(type_name, row=None):
    # real room types have hand written text above and the rest come from their db row
    photo = room_photo(type_name)
    if type_name in ROOM_TYPES:
        meta = dict(ROOM_TYPES[type_name])
    else:
        row = row or {}
        feats = [("bed", row.get("bed_config") or "Bed")]
        if row.get("has_balcony"):
            feats.append(("balcony", "Balcony"))
        feats.append(("ac", "A/C"))
        meta = {
            "slug": type_name.lower().replace(" ", "-"),
            "label": type_name,
            "blurb": row.get("description") or "",
            "detail": [],
            "notes": [],
            "feats": feats,
            "photos": [{"src": photo, "label": type_name},
                       {"src": "/static/img/riad-terrace.jpg", "label": "Terrace"},
                       {"src": "/static/img/riad-gallery.jpg", "label": "House"}],
        }
    meta["photo"] = photo
    return meta


_maps_q = quote(f"{PROPERTY['address']}, {PROPERTY['city']}")
PROPERTY["maps_url"] = "https://maps.app.goo.gl/t28pAa24dmof4osC6"
PROPERTY["maps_embed"] = f"https://maps.google.com/maps?q={_maps_q}&z=16&output=embed"
