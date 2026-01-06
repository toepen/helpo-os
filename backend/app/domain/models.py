from datetime import datetime
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, ENUM as PgEnum
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector
import enum
from enum import Enum as PyEnum


class Base(AsyncAttrs, DeclarativeBase):
    """Base for all models."""


class TenantMixin:
    """Ensures every table has a tenant_id and indexes it."""

    tenant_id: Mapped[str] = mapped_column(String(50), ForeignKey("tenants.id"), nullable=False, index=True)


class BusinessType(str, PyEnum):
    GASTRONOMY = "GASTRONOMY"
    RETAIL = "RETAIL"
    SERVICES = "SERVICES"
    CRAFTSMANSHIP = "CRAFTSMANSHIP"
    DRIVING_SCHOOL = "DRIVING_SCHOOL"


class ConversationMode(str, enum.Enum):
    AI = "AI"
    HUMAN = "HUMAN"


class MessageChannel(str, enum.Enum):
    WHATSAPP = "WHATSAPP"
    WEB = "WEB"
    SIMULATOR = "SIMULATOR"
    INSTAGRAM = "INSTAGRAM"
    TELEGRAM = "TELEGRAM"
    SIGNAL = "SIGNAL"


class MessageDirection(str, enum.Enum):
    INBOUND = "INBOUND"
    OUTBOUND = "OUTBOUND"


class MessageSender(str, enum.Enum):
    USER = "USER"
    BOT = "BOT"
    AGENT = "AGENT"
    SYSTEM = "SYSTEM"


class Tenant(Base):
    """Represents the Restaurant/Imbiss."""

    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)  # e.g., 'dusseldorf-kebab-01'
    whatsapp_phone_id: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    whatsapp_waba_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    # Config for tone: 'DU' (Casual) or 'SIE' (Formal)
    language_style: Mapped[str] = mapped_column(String(10), default="DU")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    lat: Mapped[float] = mapped_column(Float, nullable=True)  # Restaurant latitude
    lng: Mapped[float] = mapped_column(Float, nullable=True)  # Restaurant longitude
    delivery_radius_km: Mapped[float] = mapped_column(Float, default=5.0)  # Default 5km radius
    menu_image_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    tax_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    business_type: Mapped[BusinessType] = mapped_column(
        PgEnum(BusinessType, name="business_type_enum", create_type=False),
        default=BusinessType.GASTRONOMY,
        nullable=False,
    )
    street: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    zip_code: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    tenant_users: Mapped[List["TenantUser"]] = relationship(back_populates="tenant")
    customers: Mapped[List["Customer"]] = relationship(back_populates="tenant")


class Menu(Base, TenantMixin):
    __tablename__ = "menus"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    items: Mapped[List["MenuItem"]] = relationship(back_populates="menu")


class MenuItem(Base, TenantMixin):
    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(50), default="Allgemein")  # e.g. "Hauptgerichte", "Getränke"
    menu_id: Mapped[int] = mapped_column(ForeignKey("menus.id"))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[Optional[str]] = mapped_column(String(255))
    price_cents: Mapped[int] = mapped_column(Integer)
    image_url: Mapped[Optional[str]] = mapped_column(String)  # Google Cloud Storage URL
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)  # The "86" (Sold Out) toggle
    allergens: Mapped[list[str]] = mapped_column(ARRAY(String), default=[])
    allergens_text: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    dietary_tags: Mapped[list[str]] = mapped_column(ARRAY(String), default=[])
    chef_notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    is_alcohol: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=text("now()"),
        onupdate=datetime.utcnow,
    )

    menu: Mapped["Menu"] = relationship(back_populates="items")


class OrderType(str, enum.Enum):
    DELIVERY = "DELIVERY"
    PICKUP = "PICKUP"
    DINE_IN = "DINE_IN"


class RequestStatus(str, enum.Enum):
    NEW = "NEW"
    QUALIFYING = "QUALIFYING"
    OFFER_SENT = "OFFER_SENT"
    SCHEDULED = "SCHEDULED"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    DECLINED = "DECLINED"
    ARCHIVED = "ARCHIVED"


class RequestUrgency(str, enum.Enum):
    EMERGENCY = "EMERGENCY"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class RequestSource(str, enum.Enum):
    WHATSAPP = "WHATSAPP"
    FLOW = "FLOW"
    VOICE = "VOICE"
    WEB = "WEB"


class PaymentStatus(str, enum.Enum):
    UNPAID = "UNPAID"
    PENDING = "PENDING"
    PAID = "PAID"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"
    REFUNDED_PARTIAL = "REFUNDED_PARTIAL"
    DISPUTED = "DISPUTED"
    ON_HOLD = "ON_HOLD"


class Order(Base, TenantMixin):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)  # UUID
    customer_phone_hash: Mapped[str] = mapped_column(String(64), index=True)  # GDPR: Hash phone
    customer_phone_id: Mapped[Optional[str]] = mapped_column(ForeignKey("customers.phone_id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="NEW")  # NEW, COOKING, READY, DONE, CANCELLED
    payment_status: Mapped[PaymentStatus] = mapped_column(
        PgEnum(PaymentStatus, name="payment_status_enum", create_type=False),
        default=PaymentStatus.UNPAID,
        nullable=False,
    )
    total_cents: Mapped[int] = mapped_column(Integer, default=0)
    order_code: Mapped[Optional[str]] = mapped_column(String(6), nullable=True, index=True)
    raw_text_input: Mapped[Optional[str]] = mapped_column(String, nullable=True)  # For debug, purge after 30 days
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))
    delivery_address_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    invoice_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    order_type: Mapped[OrderType] = mapped_column(
        PgEnum(OrderType, name="order_type_enum"), default=OrderType.DELIVERY, nullable=False
    )
    payment_method: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    requested_pickup_time: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    customer_name: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    refund_cents: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    disputed: Mapped[bool] = mapped_column(Boolean, default=False)
    delivery_provider: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    delivery_external_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    delivery_tracking_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    delivery_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    driver_id: Mapped[Optional[str]] = mapped_column(ForeignKey("drivers.id"), nullable=True)

    items: Mapped[List["OrderItem"]] = relationship(back_populates="order")
    customer: Mapped[Optional["Customer"]] = relationship("Customer", back_populates="orders")


class OrderItem(Base, TenantMixin):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    item_name: Mapped[str] = mapped_column(String(100))  # Snapshot name in case menu changes
    quantity: Mapped[int] = mapped_column(Integer)
    customization: Mapped[Optional[str]] = mapped_column(String)  # e.g. "Ohne Zwiebeln"
    price_cents: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    order: Mapped["Order"] = relationship(back_populates="items")


class Appointment(Base, TenantMixin):
    __tablename__ = "appointments"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    customer_name: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    customer_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    customer_phone_id: Mapped[Optional[str]] = mapped_column(ForeignKey("customers.phone_id"), nullable=True)
    party_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=90)
    status: Mapped[str] = mapped_column(String(20), default="PENDING")
    notes: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="WHATSAPP")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))

class Request(Base, TenantMixin):
    __tablename__ = "requests"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    customer_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    customer_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    customer_phone_id: Mapped[Optional[str]] = mapped_column(ForeignKey("customers.phone_id"), nullable=True)
    address_json: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    object_type: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    urgency: Mapped[RequestUrgency] = mapped_column(
        PgEnum(RequestUrgency, name="request_urgency_enum", create_type=False),
        default=RequestUrgency.MEDIUM,
        nullable=False,
    )
    status: Mapped[RequestStatus] = mapped_column(
        PgEnum(RequestStatus, name="request_status_enum", create_type=False),
        default=RequestStatus.NEW,
        nullable=False,
    )
    preferred_windows: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    source: Mapped[RequestSource] = mapped_column(
        PgEnum(RequestSource, name="request_source_enum", create_type=False),
        default=RequestSource.WHATSAPP,
        nullable=False,
    )
    emergency_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    summary_text: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, onupdate=datetime.utcnow)

    attachments: Mapped[List["RequestAttachment"]] = relationship(back_populates="request")
    history: Mapped[List["RequestStatusHistory"]] = relationship(back_populates="request")
    quotes: Mapped[List["RequestQuote"]] = relationship(back_populates="request")
    invoices: Mapped[List["RequestInvoice"]] = relationship(back_populates="request")


class RequestAttachment(Base, TenantMixin):
    __tablename__ = "request_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("requests.id"), nullable=False)
    media_url: Mapped[str] = mapped_column(String, nullable=False)
    media_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    label: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))

    request: Mapped["Request"] = relationship(back_populates="attachments")


class RequestStatusHistory(Base, TenantMixin):
    __tablename__ = "request_status_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("requests.id"), nullable=False)
    from_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))

    request: Mapped["Request"] = relationship(back_populates="history")


class RequestQuote(Base, TenantMixin):
    __tablename__ = "request_quotes"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("requests.id"), nullable=False)
    line_items: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    total_cents: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="EUR")
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))

    request: Mapped["Request"] = relationship(back_populates="quotes")


class RequestInvoice(Base, TenantMixin):
    __tablename__ = "request_invoices"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("requests.id"), nullable=False)
    invoice_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="OPEN")
    issued_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))

    request: Mapped["Request"] = relationship(back_populates="invoices")


class Driver(Base, TenantMixin):
    __tablename__ = "drivers"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    pin_code: Mapped[str] = mapped_column(String(20))
    cash_in_hand: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class DriverSession(Base, TenantMixin):
    __tablename__ = "driver_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    driver_id: Mapped[str] = mapped_column(ForeignKey("drivers.id"), nullable=False)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))

class FailedEvent(Base, TenantMixin):
    __tablename__ = "failed_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payload: Mapped[dict] = mapped_column(JSON)
    error: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class TenantSettings(Base, TenantMixin):
    """
    Stores the 'Brain' of the restaurant.
    """

    __tablename__ = "tenant_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opening_hours: Mapped[str] = mapped_column(String, default="Mo-So: 12:00 - 22:00")
    payment_methods: Mapped[str] = mapped_column(String, default="Barzahlung, PayPal")
    address_imprint: Mapped[str] = mapped_column(String, default="Musterstr. 1, Berlin")
    ai_persona_instructions: Mapped[str] = mapped_column(String, default="Sei höflich und effizient.")
    locale: Mapped[str] = mapped_column(String, default="de")
    payment_config: Mapped[dict] = mapped_column(
        JSONB,
        default={
            "cash_enabled": True,
            "card_at_door_enabled": False,
            "paypal_enabled": False,
            "stripe_enabled": False,
            "payment_provider": "CASH",
            "stripe_account_id": None,
            "paypal_client_id": None,
            "paypal_client_secret": None,
            "paypal_sandbox_enabled": True,
            "sells_alcohol": False,
        },
    )
    feature_flags: Mapped[dict] = mapped_column(JSONB, default={})
    message_storage_mode: Mapped[str] = mapped_column(String(20), default="redacted")
    message_retention_days: Mapped[int] = mapped_column(Integer, default=30)
    ui_theme: Mapped[dict] = mapped_column(JSONB, default={})
    entitlements: Mapped[dict] = mapped_column(JSONB, default={})
    reply_mode: Mapped[str] = mapped_column(String, default="TEXT")
    voice_config: Mapped[dict] = mapped_column(JSONB, default={})
    menu_source: Mapped[dict] = mapped_column(JSONB, default={})
    appointment_mode: Mapped[str] = mapped_column(String, default="NONE")
    appointment_provider_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    appointment_slot_minutes: Mapped[int] = mapped_column(Integer, default=90)
    appointment_capacity: Mapped[int] = mapped_column(Integer, default=0)
    appointment_grace_minutes: Mapped[int] = mapped_column(Integer, default=30)
    appointment_notify_phone: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    handover_notify_phone: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    handover_timeout_minutes: Mapped[int] = mapped_column(Integer, default=60)
    delivery_provider: Mapped[str] = mapped_column(String(20), default="NONE")
    delivery_api_key: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    delivery_client_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    delivery_customer_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    delivery_webhook_secret: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    driver_notify_whatsapp: Mapped[bool] = mapped_column(Boolean, default=True)
    whatsapp_business_number: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    minimum_order_cents: Mapped[int] = mapped_column(Integer, default=0)
    delivery_fee_cents: Mapped[int] = mapped_column(Integer, default=0)
    vat_rate_percent: Mapped[float] = mapped_column(Float, default=19.0)
    data_region: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    consent_policy_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    consent_policy_version: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    consent_require_whatsapp: Mapped[bool] = mapped_column(Boolean, default=True)
    consent_require_llm_text: Mapped[bool] = mapped_column(Boolean, default=True)
    consent_require_llm_voice: Mapped[bool] = mapped_column(Boolean, default=True)
    consent_require_llm_vision: Mapped[bool] = mapped_column(Boolean, default=True)
    consent_admin_accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    consent_admin_accepted_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    consent_admin_policy_version: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)


class WhatsAppFlowKey(Base):
    __tablename__ = "whatsapp_flow_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    waba_id: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    public_key_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    public_key_pem: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    private_key_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=text("now()"),
        onupdate=datetime.utcnow,
    )


class WhatsappTemplate(Base, TenantMixin):
    __tablename__ = "whatsapp_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, index=True)
    locale: Mapped[str] = mapped_column(String, default="de", index=True)
    event_type: Mapped[str] = mapped_column(String, index=True)
    header_text: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    body_text: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    footer_text: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    header_vars: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    body_vars: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    footer_vars: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class LlmCacheEntry(Base, TenantMixin):
    __tablename__ = "llm_cache_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    locale: Mapped[Optional[str]] = mapped_column(String, nullable=True, index=True)
    namespace: Mapped[str] = mapped_column(String, index=True)
    request_text: Mapped[str] = mapped_column(Text)
    response_text: Mapped[str] = mapped_column(Text)
    send_menu: Mapped[bool] = mapped_column(Boolean, default=False)
    menu_signature: Mapped[Optional[str]] = mapped_column(String, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class MenuModifier(Base, TenantMixin):
    """
    Configurable options for menu items.
    """

    __tablename__ = "menu_modifiers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String)
    price_delta_cents: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String)


class UserRole(str, PyEnum):
    OWNER = "OWNER"
    KITCHEN = "KITCHEN"


class TenantUser(Base):
    __tablename__ = "tenant_users"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_tenant_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String, default=UserRole.OWNER.value)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))

    tenant: Mapped["Tenant"] = relationship(back_populates="tenant_users")
    user: Mapped["User"] = relationship(back_populates="tenant_memberships")


class User(Base):
    """
    Mapping between Identity Provider (Firebase) and our Tenant.
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True)  # Firebase UID
    email: Mapped[str] = mapped_column(String, unique=True, index=True)
    full_name: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))

    tenant_memberships: Mapped[List["TenantUser"]] = relationship(back_populates="user")


class FaqEntry(Base, TenantMixin):
    __tablename__ = "faq_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    locale: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    menu_item_id: Mapped[Optional[int]] = mapped_column(ForeignKey("menu_items.id"), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, onupdate=datetime.utcnow)


class FaqTemplate(Base):
    __tablename__ = "faq_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vertical: Mapped[str] = mapped_column(String(40), index=True)
    locale: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    question: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class KnowledgeDocument(Base, TenantMixin):
    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    file_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    content_type: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    locale: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class KnowledgeChunk(Base, TenantMixin):
    __tablename__ = "knowledge_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("knowledge_documents.id"), nullable=False)
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[Optional[list[float]]] = mapped_column(Vector(1536), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class Customer(Base, TenantMixin):
    __tablename__ = "customers"

    phone_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    marketing_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    last_order_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    first_name: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    total_orders: Mapped[int] = mapped_column(Integer, default=0)
    preferred_locale: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    last_order_summary: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    consent_status: Mapped[str] = mapped_column(String(20), default="PENDING")
    consent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    consent_source: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    consent_policy_version: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    consent_policy_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    consent_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_llm_text: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_llm_voice: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_llm_vision: Mapped[bool] = mapped_column(Boolean, default=False)

    orders: Mapped[List["Order"]] = relationship("Order", back_populates="customer")
    tenant: Mapped["Tenant"] = relationship(back_populates="customers")


class ConsentEvent(Base, TenantMixin):
    __tablename__ = "consent_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subject_type: Mapped[str] = mapped_column(String(20))
    subject_id: Mapped[str] = mapped_column(String(120))
    consent_type: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    source: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    policy_version: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    policy_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class Conversation(Base, TenantMixin):
    __tablename__ = "conversations"
    __table_args__ = (UniqueConstraint("tenant_id", "channel", "external_id", name="uq_conversation_identity"),)

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    channel: Mapped[MessageChannel] = mapped_column(
        PgEnum(MessageChannel, name="message_channel_enum", create_type=False),
        nullable=False,
    )
    external_id: Mapped[str] = mapped_column(String(100), nullable=False)
    display_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    language: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    mode: Mapped[ConversationMode] = mapped_column(
        PgEnum(ConversationMode, name="conversation_mode_enum", create_type=False),
        default=ConversationMode.AI,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), default="OPEN")
    last_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_human_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_read_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

class BroadcastCampaign(Base, TenantMixin):
    __tablename__ = "broadcasts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String)
    template_name: Mapped[str] = mapped_column(String)
    target_audience: Mapped[str] = mapped_column(String, default="ALL")  # ALL, LOST_CUSTOMERS
    sent_count: Mapped[int] = mapped_column(Integer, default=0)
    cost_eur: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String, default="DRAFT")  # PENDING, SENDING, COMPLETED
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))
    scheduled_for: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class Review(Base, TenantMixin):
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("tenant_id", "order_id", name="uq_review_tenant_order"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[Optional[str]] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class WebhookEvent(Base, TenantMixin):
    __tablename__ = "webhook_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    source: Mapped[str] = mapped_column(String, default="stripe")
    payload: Mapped[dict] = mapped_column(JSON)
    processed_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class ConversationMessage(Base, TenantMixin):
    __tablename__ = "conversation_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phone: Mapped[str] = mapped_column(String(50), index=True)
    role: Mapped[str] = mapped_column(String(10))  # human / ai
    content: Mapped[str] = mapped_column(String)
    external_message_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    conversation_id: Mapped[Optional[str]] = mapped_column(ForeignKey("conversations.id"), nullable=True, index=True)
    channel: Mapped[Optional[MessageChannel]] = mapped_column(
        PgEnum(MessageChannel, name="message_channel_enum", create_type=False),
        nullable=True,
    )
    direction: Mapped[Optional[MessageDirection]] = mapped_column(
        PgEnum(MessageDirection, name="message_direction_enum", create_type=False),
        nullable=True,
    )
    sender_type: Mapped[Optional[MessageSender]] = mapped_column(
        PgEnum(MessageSender, name="message_sender_enum", create_type=False),
        nullable=True,
    )
    payload: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    delivery_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    delivery_status_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    delivery_error_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    delivery_error_title: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class MessageEntity(Base, TenantMixin):
    __tablename__ = "message_entities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_message_id: Mapped[int] = mapped_column(
        ForeignKey("conversation_messages.id"), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(String(20))
    value: Mapped[str] = mapped_column(String(320))
    masked_value: Mapped[Optional[str]] = mapped_column(String(320), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class MessageStatusEvent(Base, TenantMixin):
    __tablename__ = "message_status_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_message_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("conversation_messages.id"), nullable=True, index=True
    )
    external_message_id: Mapped[str] = mapped_column(String(120), index=True)
    status: Mapped[str] = mapped_column(String(20))
    status_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    error_title: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    raw_payload: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))


class MarketingOptOut(Base, TenantMixin):
    __tablename__ = "marketing_optouts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phone: Mapped[str] = mapped_column(String(50), index=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("now()"))
from pgvector.sqlalchemy import Vector
