from pydantic import BaseModel, EmailStr
from typing import Optional


class OrderCreate(BaseModel):
    bus_id: int
    customer_name: str
    phone: str
    email: Optional[EmailStr] = None
