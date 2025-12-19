from typing import Literal

from pydantic import BaseModel, Field
from app.domain.models import BusinessType

# The allowed statuses in our Kanban board
OrderStatus = Literal["NEW", "COOKING", "READY", "DELIVERED", "CANCELLED"]


class OrderStatusUpdate(BaseModel):
    status: OrderStatus
    # Optional: Admin can add a specific delay time or note
    estimated_time_minutes: int | None = Field(None, description="Optional time estimate for customer")
    requested_pickup_time: str | None = Field(None, description="ISO datetime for pickup (optional)")


class MenuItemCreate(BaseModel):
    name: str
    price_cents: int
    description: str | None = None
    category: str | None = "Allgemein"
    image_url: str | None = None


class MenuItemUpdate(BaseModel):
    name: str | None = None
    price_cents: int | None = None
    description: str | None = None
    category: str | None = None
    image_url: str | None = None
    allergens: list[str] | None = None
    dietary_tags: list[str] | None = None
    chef_notes: str | None = None
    is_alcohol: bool | None = None


class TenantRegistration(BaseModel):
    name: str = Field(..., min_length=3)
    business_type: BusinessType = BusinessType.GASTRONOMY
    slug: str = Field(..., min_length=3, pattern="^[a-z0-9-]+$")
    address: str | None = None


class UserRegistrationResponse(BaseModel):
    uid: str
    email: str
    tenant_id: str
    role: str
