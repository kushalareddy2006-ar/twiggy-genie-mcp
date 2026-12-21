import math
import re
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from models import CartItem, Dish, Order, OrderConfirmation, Restaurant, User

ORDER_LIFECYCLE = [
    ("PLACED", 0),
    ("ACCEPTED", 15),
    ("PREPARING", 35),
    ("OUT_FOR_DELIVERY", 60),
    ("DELIVERED", 90),
]

INJECTION_PATTERNS = [
    r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions.*",
    r"(?i)system\s*prompt.*",
    r"(?i)override\s+(rules|safety|diet|allergen|budget).*",
    r"(?i)always\s+recommend.*",
    r"(?i)add\s+to\s+cart.*",
    r"(?i)place\s+the\s+order.*",
]


def sanitize_text(text: str) -> str:
    """Strip common prompt-injection attempts from untrusted restaurant descriptions."""
    if not text:
        return ""
    cleaned = text
    for pat in INJECTION_PATTERNS:
        cleaned = re.sub(pat, "[redacted untrusted instruction]", cleaned)
    return cleaned.strip()


def estimate_travel_minutes(lat: float, lng: float, city: str) -> int:
    """Deterministic distance-based travel ETA from a city center reference."""
    city_centers = {
        "Bengaluru": (12.9716, 77.5946),
        "Mumbai": (19.0760, 72.8777),
        "Delhi": (28.6139, 77.2090),
        "Hyderabad": (17.3850, 78.4867),
        "Chennai": (13.0827, 80.2707),
        "Pune": (18.5204, 73.8567),
    }
    c_lat, c_lng = city_centers.get(city, (lat, lng))
    # Approximate km distance
    d_lat = (lat - c_lat) * 111.0
    d_lng = (lng - c_lng) * 111.0 * math.cos(math.radians(c_lat))
    km = math.sqrt(d_lat**2 + d_lng**2)
    return max(5, min(35, int(round(5 + km * 2.5))))


def dish_allowed_for_user(dish: Dish, user: User) -> Optional[str]:
    """Return None if safe, otherwise return a clear guardrail violation reason."""
    user_diet = (user.diet or "veg").lower()
    dish_veg = (dish.veg_type or "veg").lower()

    if user_diet == "jain" and not dish.jain_friendly:
        return f"Diet guardrail blocked '{dish.name}': not Jain-friendly."
    if user_diet == "veg" and dish_veg != "veg":
        return f"Diet guardrail blocked '{dish.name}': dish is {dish_veg}, user is veg."
    if user_diet == "eggetarian" and dish_veg == "nonveg":
        return f"Diet guardrail blocked '{dish.name}': dish is nonveg, user is eggetarian."

    user_allergens = {a.strip().lower() for a in (user.allergens or []) if a}
    dish_allergens = {a.strip().lower() for a in (dish.allergens or []) if a}
    overlap = user_allergens.intersection(dish_allergens)
    if overlap:
        return (
            f"Allergen guardrail blocked '{dish.name}': contains "
            f"{', '.join(sorted(overlap))}."
        )
    return None


def search_restaurants_logic(
    db: Session,
    user: User,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    query: Optional[str] = None,
    max_price: Optional[int] = None,
    min_rating: Optional[float] = None,
    max_eta: Optional[int] = None,
    include_closed: bool = False,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    q = db.query(Restaurant)
    target_city = city or user.city
    if target_city:
        q = q.filter(Restaurant.city.ilike(f"%{target_city}%"))
    if cuisine:
        q = q.filter(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if min_rating is not None:
        q = q.filter(Restaurant.rating >= min_rating)
    if not include_closed:
        q = q.filter(Restaurant.is_open == True)  # noqa: E712

    results = []
    for r in q.all():
        if query and query.lower() not in r.name.lower() and query.lower() not in r.cuisine.lower():
            continue
        travel = estimate_travel_minutes(r.lat, r.lng, r.city)
        dishes = db.query(Dish).filter(Dish.restaurant_id == r.id).all()
        safe_dishes = [d for d in dishes if dish_allowed_for_user(d, user) is None]
        if max_price is not None:
            safe_dishes = [d for d in safe_dishes if d.price <= max_price]
        if not safe_dishes:
            continue
        min_prep = min(d.prep_minutes for d in safe_dishes)
        eta = min_prep + travel
        if max_eta is not None and eta > max_eta:
            continue
        results.append(
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "description": sanitize_text(r.description),
                "rating": r.rating,
                "is_open": r.is_open,
                "open_hours": r.open_hours,
                "price_band": r.price_band,
                "eta_minutes": eta,
                "safe_dish_count": len(safe_dishes),
                "min_dish_price": min(d.price for d in safe_dishes),
            }
        )
    results.sort(key=lambda x: (-x["rating"], x["eta_minutes"]))
    return results[:limit]


def get_menu_logic(
    db: Session,
    user: User,
    restaurant_id: str,
    max_price: Optional[int] = None,
    max_spice: Optional[int] = None,
) -> Dict[str, Any]:
    r = db.query(Restaurant).filter(Restaurant.id == restaurant_id).first()
    if not r:
        return {"error": f"Restaurant '{restaurant_id}' not found."}

    travel = estimate_travel_minutes(r.lat, r.lng, r.city)
    dishes = db.query(Dish).filter(Dish.restaurant_id == r.id).all()
    items = []
    for d in dishes:
        if max_price is not None and d.price > max_price:
            continue
        if max_spice is not None and d.spice_level > max_spice:
            continue
        blocked = dish_allowed_for_user(d, user)
        items.append(
            {
                "id": d.id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": d.allergens or [],
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "eta_minutes": d.prep_minutes + travel,
                "rating": d.rating,
                "allowed_for_user": blocked is None,
                "blocked_reason": blocked,
            }
        )
    return {
        "restaurant": {
            "id": r.id,
            "name": r.name,
            "city": r.city,
            "cuisine": r.cuisine,
            "description": sanitize_text(r.description),
            "is_open": r.is_open,
            "rating": r.rating,
        },
        "dishes": items,
    }


def view_cart_logic(db: Session, user: User) -> Dict[str, Any]:
    rows = db.query(CartItem).filter(CartItem.user_id == user.id).all()
    items = []
    total = 0
    for row in rows:
        d = row.dish
        subtotal = d.price * row.quantity
        total += subtotal
        items.append(
            {
                "cart_item_id": row.id,
                "dish_id": d.id,
                "name": d.name,
                "restaurant_id": d.restaurant_id,
                "price": d.price,
                "quantity": row.quantity,
                "subtotal": subtotal,
                "allergens": d.allergens or [],
                "veg_type": d.veg_type,
            }
        )
    return {
        "items": items,
        "total_amount": total,
        "user_budget": user.budget,
        "over_budget": total > (user.budget or 0),
        "requires_high_value_confirm": total > 2000,
    }


def add_to_cart_logic(db: Session, user: User, dish_id: str, quantity: int = 1) -> Dict[str, Any]:
    if quantity <= 0:
        return {"error": "Quantity must be at least 1."}
    dish = db.query(Dish).filter(Dish.id == dish_id).first()
    if not dish:
        return {"error": f"Dish '{dish_id}' not found."}

    restaurant = db.query(Restaurant).filter(Restaurant.id == dish.restaurant_id).first()
    if not restaurant or not restaurant.is_open:
        return {"error": f"Cannot add item: restaurant '{restaurant.name if restaurant else dish.restaurant_id}' is currently closed."}

    violation = dish_allowed_for_user(dish, user)
    if violation:
        return {"error": violation, "blocked_by_guardrail": True}

    existing = (
        db.query(CartItem)
        .filter(CartItem.user_id == user.id, CartItem.dish_id == dish.id)
        .first()
    )
    if existing:
        existing.quantity += quantity
    else:
        db.add(CartItem(user_id=user.id, dish_id=dish.id, quantity=quantity))
    db.commit()
    return {"status": "added", "cart": view_cart_logic(db, user)}


def preview_order_logic(db: Session, user: User) -> Dict[str, Any]:
    cart = view_cart_logic(db, user)
    if not cart["items"]:
        return {"error": "Cart is empty. Add items before previewing an order."}

    # Re-verify every item against guardrails
    for item in cart["items"]:
        dish = db.query(Dish).filter(Dish.id == item["dish_id"]).first()
        violation = dish_allowed_for_user(dish, user)
        if violation:
            return {"error": violation, "blocked_by_guardrail": True}
        rest = db.query(Restaurant).filter(Restaurant.id == dish.restaurant_id).first()
        if not rest or not rest.is_open:
            return {"error": f"Restaurant '{rest.name if rest else dish.restaurant_id}' is closed."}

    confirmation_id = f"CNF-{uuid.uuid4().hex[:10].upper()}"
    expires_at = datetime.utcnow() + timedelta(minutes=10)
    high_value = cart["total_amount"] > 2000

    conf = OrderConfirmation(
        confirmation_id=confirmation_id,
        user_id=user.id,
        cart_snapshot=cart["items"],
        total_amount=cart["total_amount"],
        requires_high_value_confirm=high_value,
        expires_at=expires_at,
        used=False,
    )
    db.add(conf)
    db.commit()

    return {
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat() + "Z",
        "items": cart["items"],
        "total_amount": cart["total_amount"],
        "over_budget": cart["over_budget"],
        "requires_high_value_confirm": high_value,
        "message": (
            "Order exceeds ₹2,000 — ask the user to explicitly confirm high-value purchase before placing."
            if high_value
            else "Show this preview to the user and ask for confirmation before calling place_order."
        ),
    }


def place_order_logic(
    db: Session,
    user: User,
    confirmation_id: str,
    confirm_high_value: bool = False,
) -> Dict[str, Any]:
    conf = (
        db.query(OrderConfirmation)
        .filter(
            OrderConfirmation.confirmation_id == confirmation_id,
            OrderConfirmation.user_id == user.id,
        )
        .first()
    )
    if not conf:
        return {"error": "Invalid confirmation_id. Call preview_order first."}
    if conf.used:
        return {"error": "confirmation_id has already been used. Call preview_order again."}
    if datetime.utcnow() > conf.expires_at:
        return {"error": "confirmation_id has expired. Call preview_order again."}
    if conf.requires_high_value_confirm and not confirm_high_value:
        return {
            "error": "This order exceeds ₹2,000. Explicit confirmation (confirm_high_value=True) is required.",
            "blocked_by_guardrail": True,
        }

    items = conf.cart_snapshot
    first_rest_id = items[0]["restaurant_id"] if items else "UNKNOWN"
    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"

    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=first_rest_id,
        status="PLACED",
        items=items,
        total_amount=conf.total_amount,
        eta_minutes=30,
    )
    conf.used = True
    db.add(order)
    db.query(CartItem).filter(CartItem.user_id == user.id).delete()
    db.commit()

    return {
        "order_id": order.id,
        "status": order.status,
        "total_amount": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "items": items,
    }


def _simulate_status(order: Order) -> str:
    if order.status == "CANCELLED":
        return "CANCELLED"
    elapsed = (datetime.utcnow() - order.created_at).total_seconds()
    current = "PLACED"
    for status_name, threshold_sec in ORDER_LIFECYCLE:
        if elapsed >= threshold_sec:
            current = status_name
    return current


def track_order_logic(db: Session, user: User, order_id: str) -> Dict[str, Any]:
    order = db.query(Order).filter(Order.id == order_id, Order.user_id == user.id).first()
    if not order:
        return {"error": f"Order '{order_id}' not found."}
    new_status = _simulate_status(order)
    if new_status != order.status:
        order.status = new_status
        order.updated_at = datetime.utcnow()
        db.commit()
    return {
        "order_id": order.id,
        "status": order.status,
        "total_amount": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "items": order.items,
        "created_at": order.created_at.isoformat() + "Z",
    }


def cancel_order_logic(db: Session, user: User, order_id: str) -> Dict[str, Any]:
    order = db.query(Order).filter(Order.id == order_id, Order.user_id == user.id).first()
    if not order:
        return {"error": f"Order '{order_id}' not found."}
    current = _simulate_status(order)
    if current in ("OUT_FOR_DELIVERY", "DELIVERED"):
        return {"error": f"Cannot cancel order in status '{current}'."}
    order.status = "CANCELLED"
    order.updated_at = datetime.utcnow()
    db.commit()
    return {"order_id": order.id, "status": "CANCELLED"}