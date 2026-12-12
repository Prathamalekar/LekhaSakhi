"""Invented LGD-shaped places for tests. Not real LGD codes: real state codes stop below 99."""

from app.core.database import SYSTEM, scoped_session
from app.registry.locations import import_locations

PLACES = [
    {"level": "state", "lgd_code": "99", "name": "Test Pradesh", "name_local": "टेस्ट प्रदेश"},
    {"level": "district", "lgd_code": "9901", "name": "Rampur Test", "parent_code": "99"},
    {"level": "block", "lgd_code": "990101", "name": "Sundarpur Block", "parent_code": "9901"},
    {"level": "gram_panchayat", "lgd_code": "99010101", "name": "Sundarpur GP", "parent_code": "990101"},
    {"level": "village", "lgd_code": "9901010101", "name": "Sundarpur", "name_local": "सुंदरपुर",
     "parent_code": "99010101"},
    {"level": "village", "lgd_code": "9901010102", "name": "Kheda", "parent_code": "99010101"},
]
VILLAGE, GP, BLOCK = "9901010101", "99010101", "990101"


def load_places(engine) -> None:
    with scoped_session(engine, SYSTEM) as s:
        import_locations(s, PLACES)
        s.commit()
