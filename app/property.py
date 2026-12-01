PROPERTY = {
    "name": "Riad Safir Marrakech",
    "tagline": "Courtyard calm in the Medina",
    "score": "9.0",
    "score_label": "Wonderful",
    "reviews": 162,
    "stars": 3,
    "address": "141 Derb Aghrab, Bab Aylan, Medina",
    "city": "Marrakech, Morocco",
    "distance": "Fifteen minutes on foot to Jemaa el-Fna",
    "phone": "+212 80 85 23 247",
    "email": "reservation@riad-safir.com",
    "blurb": (
        "A small riad behind Bab Aylan. Cool courtyard, pool, and hammam. "
        "Najat cooks Moroccan meals at home pace. Rooms stay cool. "
        "We keep the stay simple so you can walk the Medina."
    ),
    "amenities": [
        "Courtyard pool",
        "Spa and hammam",
        "Home cooking",
        "Free WiFi",
        "Air conditioning",
        "Roof terrace",
        "24-hour reception",
        "Airport shuttle",
    ],
    "gallery": [
        {"src": "/static/img/riad-courtyard.jpg", "alt": "Courtyard"},
        {"src": "/static/img/riad-pool.jpg", "alt": "Pool"},
        {"src": "/static/img/riad-terrace.jpg", "alt": "Terrace"},
        {"src": "/static/img/riad-lounge.jpg", "alt": "Lounge"},
        {"src": "/static/img/riad-suite.jpg", "alt": "Suite"},
        {"src": "/static/img/riad-gallery.jpg", "alt": "Riad view"},
    ],
}

ROOM_PHOTOS = {
    "Double Room": "/static/img/riad-room.jpg",
    "King Suite with Balcony": "/static/img/riad-suite.jpg",
}

DEFAULT_ROOM_PHOTO = "/static/img/riad-suite2.jpg"


def room_photo(type_name: str) -> str:
    return ROOM_PHOTOS.get(type_name, DEFAULT_ROOM_PHOTO)
