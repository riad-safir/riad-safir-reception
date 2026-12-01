"""Static property copy and photos for the guest portal."""

PROPERTY = {
    "name": "Riad Safir Marrakech",
    "tagline": "A quiet riad in the Medina",
    "score": "9.0",
    "score_label": "Wonderful",
    "reviews": 162,
    "stars": 3,
    "address": "141 Derb Aghrab, Bab Aylan, Medina",
    "city": "Marrakech, Morocco",
    "distance": "About 15 minutes walk to Jemaa el-Fna",
    "phone": "+212 80 85 23 247",
    "email": "reservation@riad-safir.com",
    "blurb": (
        "A calm riad in the middle of the Medina. Outdoor pool, spa and hammam, "
        "Moroccan cooking by our cook Najat, free WiFi, and rooms with air conditioning. "
        "We help you feel at home and enjoy Marrakech."
    ),
    "amenities": [
        "Outdoor pool",
        "Spa and hammam",
        "Restaurant",
        "Free WiFi",
        "Air conditioning",
        "Terrace",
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
