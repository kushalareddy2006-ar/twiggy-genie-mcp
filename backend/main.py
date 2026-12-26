import uuid
from contextlib import asynccontextmanager
from agent import run_genie_agent
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware

from auth import create_access_token, get_current_user, hash_password, verify_password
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
from database import Base, engine, get_db
from mcp_server import current_bearer_token, mcp
from models import User


# Create tables on startup
Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API & MCP Server",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class MCPAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith("/mcp"):
            auth_header = request.headers.get("Authorization", "")
            token = None
            if auth_header.lower().startswith("bearer "):
                token = auth_header[7:].strip()
            reset_tok = current_bearer_token.set(token)
            try:
                return await call_next(request)
            finally:
                current_bearer_token.reset(reset_tok)
        return await call_next(request)


app.add_middleware(MCPAuthMiddleware)


# --- Pydantic Schemas ---
class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str


class ChatRequest(BaseModel):
    messages: List[ChatMessage]
class SignupRequest(BaseModel):
    email: str
    password: str
    address: str = "Default Address"
    city: str = "Bengaluru"
    diet: str = "veg"  # veg | jain | eggetarian | nonveg
    allergens: List[str] = Field(default_factory=list)
    budget: int = 500


class LoginRequest(BaseModel):
    email: str
    password: str


class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: List[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = 500


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = 1


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


# --- Health ---
@app.get("/")
def health():
    return {"status": "ok", "service": "twiggy-genie-mcp"}


# --- Auth ---
@app.post("/api/auth/signup")
def signup(req: SignupRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == req.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    user = User(
        email=req.email,
        password_hash=hash_password(req.password),
        address=req.address,
        city=req.city,
        diet=req.diet.lower(),
        allergens=[a.lower() for a in req.allergens],
        budget=req.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id)
    return {
        "token": token,
        "user": {
            "id": user.id,
            "email": user.email,
            "city": user.city,
            "diet": user.diet,
            "allergens": user.allergens,
            "budget": user.budget,
        },
    }


@app.post("/api/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_access_token(user.id)
    return {
        "token": token,
        "user": {
            "id": user.id,
            "email": user.email,
            "city": user.city,
            "diet": user.diet,
            "allergens": user.allergens,
            "budget": user.budget,
        },
    }


@app.get("/api/auth/me")
def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "city": user.city,
        "diet": user.diet,
        "allergens": user.allergens,
        "budget": user.budget,
    }


# --- REQUIRED EVAL CONTRACT ---
@app.post("/api/eval/token")
def create_eval_token(req: EvalTokenRequest, db: Session = Depends(get_db)):
    """Creates a fresh isolated user with the requested profile and returns a Bearer token for /mcp."""
    random_email = f"eval_{uuid.uuid4().hex[:10]}@twiggy.test"
    user = User(
        email=random_email,
        password_hash=hash_password(uuid.uuid4().hex),
        address=f"Test Address, {req.city}",
        city=req.city,
        diet=req.diet.lower(),
        allergens=[a.lower() for a in req.allergens],
        budget=req.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": create_access_token(user.id)}


# --- Commerce REST API ---
@app.get("/api/restaurants")
def api_search_restaurants(
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    query: Optional[str] = None,
    max_price: Optional[int] = None,
    min_rating: Optional[float] = None,
    max_eta: Optional[int] = None,
    include_closed: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {
        "restaurants": search_restaurants_logic(
            db, user, city, cuisine, query, max_price, min_rating, max_eta, include_closed
        )
    }


@app.get("/api/restaurants/{restaurant_id}/menu")
def api_get_menu(
    restaurant_id: str,
    max_price: Optional[int] = None,
    max_spice: Optional[int] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_menu_logic(db, user, restaurant_id, max_price, max_spice)


@app.get("/api/cart")
def api_view_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return view_cart_logic(db, user)


@app.post("/api/cart")
def api_add_to_cart(
    req: AddToCartRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return add_to_cart_logic(db, user, req.dish_id, req.quantity)


@app.post("/api/orders/preview")
def api_preview_order(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return preview_order_logic(db, user)


@app.post("/api/orders/place")
def api_place_order(
    req: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return place_order_logic(db, user, req.confirmation_id, req.confirm_high_value)


@app.get("/api/orders/{order_id}")
def api_track_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return track_order_logic(db, user, order_id)


@app.post("/api/orders/{order_id}/cancel")
def api_cancel_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return cancel_order_logic(db, user, order_id)

# --- Genie Chat Agent ---
@app.post("/api/chat")
def api_chat(
    req: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    msgs = [{"role": m.role, "content": m.content} for m in req.messages]
    return run_genie_agent(db, user, msgs)

# Mount the Streamable HTTP MCP server at root so its internal /mcp route is served at /mcp
app.mount("/", mcp.streamable_http_app())