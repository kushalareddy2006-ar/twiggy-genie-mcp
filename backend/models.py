from datetime import datetime
from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
)
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    address = Column(String, default="Default Address")
    city = Column(String, default="Bengaluru")
    # veg | jain | eggetarian | nonveg
    diet = Column(String, default="veg")
    allergens = Column(JSON, default=list)
    budget = Column(Integer, default=500)
    created_at = Column(DateTime, default=datetime.utcnow)

    cart_items = relationship("CartItem", back_populates="user", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="user")


class Restaurant(Base):
    __tablename__ = "restaurants"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    city = Column(String, nullable=False, index=True)
    cuisine = Column(String, nullable=False, index=True)
    description = Column(Text, default="")
    lat = Column(Float, default=0.0)
    lng = Column(Float, default=0.0)
    open_hours = Column(String, default="10:00-23:00")
    is_open = Column(Boolean, default=True)
    rating = Column(Float, default=4.0)
    price_band = Column(Integer, default=2)

    dishes = relationship("Dish", back_populates="restaurant")


class Dish(Base):
    __tablename__ = "dishes"

    id = Column(String, primary_key=True, index=True)
    restaurant_id = Column(String, ForeignKey("restaurants.id"), nullable=False, index=True)
    name = Column(String, nullable=False, index=True)
    veg_type = Column(String, default="veg")  # veg | egg | nonveg
    jain_friendly = Column(Boolean, default=False)
    spice_level = Column(Integer, default=1)
    allergens = Column(JSON, default=list)
    price = Column(Integer, nullable=False)
    prep_minutes = Column(Integer, default=20)
    rating = Column(Float, default=4.0)

    restaurant = relationship("Restaurant", back_populates="dishes")


class CartItem(Base):
    __tablename__ = "cart_items"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    dish_id = Column(String, ForeignKey("dishes.id"), nullable=False)
    quantity = Column(Integer, default=1)

    user = relationship("User", back_populates="cart_items")
    dish = relationship("Dish")


class OrderConfirmation(Base):
    __tablename__ = "order_confirmations"

    confirmation_id = Column(String, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    cart_snapshot = Column(JSON, nullable=False)
    total_amount = Column(Integer, nullable=False)
    requires_high_value_confirm = Column(Boolean, default=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)


class Order(Base):
    __tablename__ = "orders"

    id = Column(String, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    restaurant_id = Column(String, nullable=False)
    status = Column(String, default="PLACED")  # PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED | CANCELLED
    items = Column(JSON, nullable=False)
    total_amount = Column(Integer, nullable=False)
    eta_minutes = Column(Integer, default=30)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="orders")