from urllib.parse import quote

PROPERTY = {
    "name": "Riad Safir",
    "tagline": "Family riad in the Medina",
    "score": "9.0",
    "score_label": "Wonderful",
    "reviews": 162,
    "stars": 3,
    "address": "141 Derb Aghrab, Bab Aylan, Medina",
    "city": "Marrakech",
    "distance": "15 min walk to Jemaa el-Fna",
    "lat": 31.6286,
    "lng": -7.9712,
    "phone": "+212 80 85 23 247",
    "email": "reservation@riad-safir.com",
    "blurb": "Five rooms, courtyard pool, hammam, and a roof terrace. Breakfast included.",
    "statement": "Five rooms, courtyard pool, hammam, and a roof terrace. Breakfast included.",
    "pillars": [],
    "amenities": [
        "Pool",
        "Hammam",
        "Home cooking",
        "WiFi",
        "A/C",
        "Roof terrace",
        "24h reception",
        "Airport shuttle",
    ],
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
    "places": [
        {"src": "/static/img/riad-gallery.jpg", "label": "Courtyard", "note": "Arches & light"},
        {"src": "/static/img/riad-hammam.jpg", "label": "Hammam", "note": "Tadelakt & steam"},
        {"src": "/static/img/riad-room.jpg", "label": "Double", "note": "Quiet nights"},
        {"src": "/static/img/riad-suite.jpg", "label": "Suite", "note": "Family space"},
        {"src": "/static/img/riad-terrace.jpg", "label": "Bath", "note": "Zellige walls"},
        {"src": "/static/img/morocco/jemaa.jpg", "label": "Jemaa", "note": "15 min walk"},
    ],
    "promo": [
        {"src": "/static/img/riad-gallery.jpg", "alt": "Courtyard", "label": "Courtyard", "kind": "riad"},
        {"src": "/static/img/riad-suite.jpg", "alt": "Suite", "label": "Suite", "kind": "riad"},
        {"src": "/static/img/riad-room.jpg", "alt": "Double", "label": "Double", "kind": "riad"},
        {"src": "/static/img/riad-hammam.jpg", "alt": "Hammam", "label": "Hammam", "kind": "riad"},
        {"src": "/static/img/riad-terrace.jpg", "alt": "Bath", "label": "Bath", "kind": "riad"},
        {"src": "/static/img/riad-lounge.jpg", "alt": "Room", "label": "Room", "kind": "riad"},
    ],
}

ROOM_PHOTOS = {
    "Double Room": "/static/img/riad-room.jpg",
    "King Suite with Balcony": "/static/img/riad-suite.jpg",
}

ROOM_TYPES = {
    "Double Room": {
        "slug": "double",
        "label": "Double",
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
        "label": "King suite",
        "blurb": "More space, a full bath, and a private balcony.",
        "detail": [
            "Worth the upgrade when you want room to sit, unpack, and stay in a bit. King bed, a real bathtub (not only a shower), a small sitting corner, and a private balcony over the riad.",
            "The balcony is the main reason people pick this. Morning coffee upstairs, or a quiet evening without going down to the courtyard. Inside you get a proper bath and enough floor space that two bags do not take over the whole room.",
            "Better for couples who want evenings in, longer stays, or anyone who hates a tight bathroom. You still share breakfast, the pool, hammam booking, and the roof terrace with the rest of the house. The suite just gives you more of your own floor.",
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
            ("sofa", "Sitting area"),
            ("ac", "A/C"),
        ],
        "photos": [
            {"src": "/static/img/riad-suite.jpg", "label": "Suite"},
            {"src": "/static/img/riad-suite2.jpg", "label": "Beds"},
            {"src": "/static/img/riad-terrace.jpg", "label": "Bath"},
            {"src": "/static/img/riad-lounge.jpg", "label": "Detail"},
            {"src": "/static/img/riad-gallery.jpg", "label": "House"},
        ],
    },
}

DEFAULT_ROOM_PHOTO = "/static/img/riad-suite2.jpg"


def room_photo(type_name: str) -> str:
    return ROOM_PHOTOS.get(type_name, DEFAULT_ROOM_PHOTO)


def room_type_meta(type_name: str) -> dict:
    return ROOM_TYPES.get(
        type_name or "",
        {
            "slug": "",
            "label": type_name or "Room",
            "blurb": "",
            "detail": [],
            "notes": [],
            "feats": [],
            "photos": [],
        },
    )


_maps_q = quote(f"{PROPERTY['address']}, {PROPERTY['city']}")
PROPERTY["maps_url"] = "https://maps.app.goo.gl/t28pAa24dmof4osC6"
PROPERTY["maps_directions"] = "https://maps.app.goo.gl/t28pAa24dmof4osC6"
PROPERTY["maps_embed"] = f"https://maps.google.com/maps?q={_maps_q}&z=16&output=embed"
_lat, _lng = PROPERTY["lat"], PROPERTY["lng"]
PROPERTY["osm_embed"] = (
    "https://www.openstreetmap.org/export/embed.html?"
    f"bbox={_lng-0.012}%2C{_lat-0.008}%2C{_lng+0.012}%2C{_lat+0.008}"
    f"&layer=mapnik&marker={_lat}%2C{_lng}"
)
PROPERTY["map_static"] = "/static/img/riad-map.jpg"
