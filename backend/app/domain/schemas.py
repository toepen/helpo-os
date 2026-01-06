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
    allergens_text: str | None = None
    dietary_tags: list[str] | None = None
    chef_notes: str | None = None
    is_alcohol: bool | None = None


class AddressLocation(BaseModel):
    lat: float
    lng: float


class TenantRegistration(BaseModel):
    name: str = Field(..., min_length=3)
    business_type: BusinessType = BusinessType.GASTRONOMY
    slug: str = Field(..., min_length=3, pattern="^[a-z0-9-]+$")
    address: str | None = None
    address_location: AddressLocation | None = None
    opening_hours: str | None = None
    whatsapp_business_number: str | None = None
    whatsapp_phone_id: str | None = None
    whatsapp_waba_id: str | None = None
    locale: str | None = None
    appointment_mode: str | None = None
    capabilities: dict | None = None
    consent_policy_url: str | None = None
    consent_policy_version: str | None = None
    consent_admin_accepted: bool | None = None


class UserRegistrationResponse(BaseModel):
    uid: str
    email: str
    tenant_id: str
    role: str


class RequestCreate(BaseModel):
    tenant_id: str
    customer_name: str | None = None
    customer_phone: str | None = None
    address_json: dict | None = None
    category: str | None = None
    object_type: str | None = None
    description: str | None = None
    urgency: str | None = None
    preferred_windows: list[str] | None = None
    source: str | None = None
    emergency_flag: bool | None = None
    summary_text: str | None = None
    status: str | None = None


class RequestUpdate(BaseModel):
    status: str | None = None
    note: str | None = None
    summary_text: str | None = None
