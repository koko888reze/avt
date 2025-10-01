from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Text, func
from sqlalchemy.orm import relationship

from .db import Base


class Bus(Base):
    __tablename__ = "buses"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    price = Column(Integer, nullable=False)  # Цена в PLN (целое число)
    location = Column(String(100), nullable=False, default="Polska")
    image_url = Column(String(500), nullable=True)

    orders = relationship("Order", back_populates="bus")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    bus_id = Column(Integer, ForeignKey("buses.id"), nullable=False)

    customer_name = Column(String(200), nullable=False)
    phone = Column(String(50), nullable=False)
    email = Column(String(200), nullable=True)

    status = Column(String(50), nullable=False, default="pending_payment")
    sms_code = Column(String(50), nullable=True)

    telegram_message_id = Column(Integer, nullable=True)
    telegram_chat_id = Column(String(50), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    bus = relationship("Bus", back_populates="orders")
