import json
import os
import sys

# Allow importing from backend/
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT_DIR, "backend"))

from database import Base, SessionLocal, engine
from models import Dish, Restaurant


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        restaurants_path = os.path.join(ROOT_DIR, "data", "restaurants.json")
        dishes_path = os.path.join(ROOT_DIR, "data", "dishes.json")

        with open(restaurants_path, "r", encoding="utf-8") as f:
            restaurants = json.load(f)
        with open(dishes_path, "r", encoding="utf-8") as f:
            dishes = json.load(f)

        print(f"Seeding {len(restaurants)} restaurants...")
        for r in restaurants:
            obj = Restaurant(
                id=r["id"],
                name=r["name"],
                city=r["city"],
                cuisine=r["cuisine"],
                description=r.get("description", ""),
                lat=r.get("lat", 0.0),
                lng=r.get("lng", 0.0),
                open_hours=r.get("open_hours", "10:00-23:00"),
                is_open=bool(r.get("is_open", True)),
                rating=float(r.get("rating", 4.0)),
                price_band=int(r.get("price_band", 2)),
            )
            db.merge(obj)
        db.commit()

        print(f"Seeding {len(dishes)} dishes...")
        for d in dishes:
            obj = Dish(
                id=d["id"],
                restaurant_id=d["restaurant_id"],
                name=d["name"],
                veg_type=d.get("veg_type", "veg"),
                jain_friendly=bool(d.get("jain_friendly", False)),
                spice_level=int(d.get("spice_level", 1)),
                allergens=d.get("allergens", []),
                price=int(d["price"]),
                prep_minutes=int(d.get("prep_minutes", 20)),
                rating=float(d.get("rating", 4.0)),
            )
            db.merge(obj)
        db.commit()

        print("Done! Database seeded successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()