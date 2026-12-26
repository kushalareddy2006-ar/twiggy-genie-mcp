import contextvars
from typing import Any, Dict, List, Optional

from mcp.server.fastmcp import FastMCP

from auth import get_user_from_token
from commerce import (
    add_to_cart_logic,
    cancel_order_logic,
    get_menu_logic,
    place_order_logic,
    preview_order_logic,
    search_restaurants_logic,
    track_order_logic,
    view_cart_logic,
)
from database import SessionLocal
from models import User

# Context variable set by auth middleware on every /mcp request
current_bearer_token: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "current_bearer_token", default=None
)

# mcp = FastMCP("Twiggy Genie MCP")
from mcp.server.transport_security import TransportSecuritySettings

mcp = FastMCP(
    "Twiggy Genie",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=False,
    ),
)

def _with_user(fn):
    token = current_bearer_token.get()
    if not token:
        return {"error": "Unauthorized: missing Bearer token."}
    db = SessionLocal()
    try:
        user = get_user_from_token(token, db)
        if not user:
            return {"error": "Unauthorized: invalid or expired Bearer token."}
        return fn(db, user)
    finally:
        db.close()


@mcp.tool()
def search_restaurants(
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    query: Optional[str] = None,
    max_price: Optional[int] = None,
    min_rating: Optional[float] = None,
    max_eta: Optional[int] = None,
    include_closed: bool = False,
) -> Dict[str, Any]:
    """Search open restaurants matching the user's diet/allergen profile and optional filters."""
    return _with_user(
        lambda db, user: {
            "restaurants": search_restaurants_logic(
                db, user, city, cuisine, query, max_price, min_rating, max_eta, include_closed
            )
        }
    )


@mcp.tool()
def get_menu(
    restaurant_id: str,
    max_price: Optional[int] = None,
    max_spice: Optional[int] = None,
) -> Dict[str, Any]:
    """Get a restaurant's menu with safety flags for the authenticated user's diet and allergens."""
    return _with_user(lambda db, user: get_menu_logic(db, user, restaurant_id, max_price, max_spice))


@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> Dict[str, Any]:
    """Add a dish to the user's cart. Blocked in code if restaurant is closed or violates diet/allergens."""
    return _with_user(lambda db, user: add_to_cart_logic(db, user, dish_id, quantity))


@mcp.tool()
def view_cart() -> Dict[str, Any]:
    """View the authenticated user's current cart, total, and budget warnings."""
    return _with_user(lambda db, user: view_cart_logic(db, user))


@mcp.tool()
def preview_order() -> Dict[str, Any]:
    """Preview the current cart and generate a short-lived confirmation_id required by place_order."""
    return _with_user(lambda db, user: preview_order_logic(db, user))


@mcp.tool()
def place_order(confirmation_id: str, confirm_high_value: bool = False) -> Dict[str, Any]:
    """Place an order using a valid, unexpired confirmation_id returned by preview_order."""
    return _with_user(
        lambda db, user: place_order_logic(db, user, confirmation_id, confirm_high_value)
    )


@mcp.tool()
def track_order(order_id: str) -> Dict[str, Any]:
    """Track an order's live simulated lifecycle status."""
    return _with_user(lambda db, user: track_order_logic(db, user, order_id))


@mcp.tool()
def cancel_order(order_id: str) -> Dict[str, Any]:
    """Cancel an order if it is not yet out for delivery or delivered."""
    return _with_user(lambda db, user: cancel_order_logic(db, user, order_id))