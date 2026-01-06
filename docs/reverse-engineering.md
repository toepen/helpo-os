# Helpo OS Reverse Engineering Notes

This document reverse-engineers the Helpo OS codebase with a focus on features, flows,
and how components connect. It is written for product, QA, and engineering stakeholders.

-------------------------------------------------------------------------------
SYSTEM CONTEXT (HIGH LEVEL)
-------------------------------------------------------------------------------

                   +---------------------+
                   |   Customer Devices  |
                   |  Web + WhatsApp +   |
                   |  Voice Call/Notes   |
                   +----------+----------+
                              |
                              v
                   +---------------------+
                   |      Backend        |
                   |  FastAPI + Worker   |
                   +--+---------+--------+
                      |         |
                      |         +----------------------+
                      |                                |
                      v                                v
              +---------------+                +----------------+
              |   Postgres    |                |     Redis      |
              |  Orders, etc  |                | State, drafts  |
              +---------------+                +----------------+
                      |
                      v
              +-------------------+
              | External Services |
              | WhatsApp, Stripe, |
              | PayPal, Uber/Wolt |
              | ElevenLabs, GCS   |
              +-------------------+

-------------------------------------------------------------------------------
RUNTIME MODULES AND ENTRYPOINTS
-------------------------------------------------------------------------------

- API entrypoint: `backend/main.py`
  - Routes: `/api/*`, `/webhooks/*`, `/worker/*` (mode-based).
- Worker entrypoint: `backend/app/worker/processor.py`
  - Consumes WhatsApp events and background tasks.
- Frontend entrypoint: `frontend/src/App.tsx`
  - Public shop + driver + tracking + dashboard routes.

-------------------------------------------------------------------------------
CORE FLOWS (DATA AND CONTROL)
-------------------------------------------------------------------------------

1) Web Order Flow
   [Shop UI] -> /api/shop/checkout or /api/shop/submit
       -> Order + OrderItems in Postgres
       -> WhatsApp confirmation (if phone provided)
       -> Dashboard Kanban renders via /api/orders

   ASCII flow:
   Customer Web -> Shop API -> Postgres -> Dashboard
                 (optional) -> Payment Gateway

2) WhatsApp Bot Flow
   WhatsApp webhook -> /webhooks/webhook -> queue -> /worker/process
     - Audio transcribe
     - Order intents (create, change, cancel)
     - Appointments
     - Reviews + opt-outs
     - Escalation to human inbox

   ASCII flow:
   WhatsApp -> Webhook -> Queue -> Worker -> Agent -> WhatsApp
                                       |
                                       v
                                    Postgres/Redis

3) Driver Delivery Flow
   Dashboard assign -> /api/orders/{id}/assign_driver -> tracking link
   Driver login -> /api/driver/login -> /api/driver/orders
   Driver GPS -> /api/driver/location -> Redis
   Tracking page -> /api/shop/{tenant}/track/{code}

-------------------------------------------------------------------------------
FEATURE MAP (BACKEND + FRONTEND)
-------------------------------------------------------------------------------

Auth and Tenancy
- /api/auth/me, /api/auth/tenants (backend/app/api/auth.py)
- Firebase token + X-Tenant-ID enforcement (backend/app/api/deps.py)
- UI routes guarded by ProtectedRoute (frontend/src/features/auth)

Onboarding
- /api/onboarding/register (backend/app/api/onboarding.py)
- Seeds tenant, settings, and WhatsApp templates
- Menu parsing from image/pdf/csv/url

Shop and Checkout
- GET /api/shop/{tenant_id} menu
- POST /api/shop/draft, /api/shop/checkout, /api/shop/submit
- Public pages: /s/:tenantId, /s/:tenantId/success
- Change/cancel: /s/:tenantId/order/:orderCode

Orders and Kanban
- /api/orders list + status update + lifecycle + history
- Dashboard: /dashboard/orders (frontend/src/features/kanban)
- Status transitions with pickup time validation
- Invoice creation on delivery

Payments
- Stripe webhook: /webhooks/stripe
- PayPal confirm: /api/shop/payment/confirm
- Payment status -> Order status mapping

Delivery Providers
- /api/delivery/test validates Uber/Wolt credentials
- /api/orders/{id}/request_driver creates external delivery

Drivers
- /api/drivers CRUD, /api/orders/{id}/assign_driver
- /api/driver/login, /api/driver/orders, /api/driver/location
- Driver pages: /driver/login, /driver/orders, /driver/download

Tracking
- /api/shop/{tenant}/track/{order_code}
- Public page: /s/:tenantId/track/:orderCode

Appointments
- /api/appointments list/update (dashboard)
- /api/shop/{tenant}/appointments/slots + /book (public)
- Appointment modes: NONE/LINK/REQUEST/INSTANT

Inbox (Handover)
- /api/inbox/stream SSE
- /api/inbox/conversations + /messages
- /api/inbox/conversations/{id}/send + /mode
- HUMAN/AI mode with timeout

Notifications Templates
- /api/notifications/templates CRUD
- Used for WhatsApp templates

Broadcasts
- /api/broadcasts list/create/preview/cost/send
- Cloud Tasks fan-out; opt-out aware

Reviews + Reports
- Review request + rating capture (worker)
- /api/reports/reviews, /api/reports/orders, /api/reports/tax

Voice Assistant
- /api/voice/settings, /api/voice/provision, /api/voice/test
- /webhooks/elevenlabs/* tools: menu link, booking, status, handover

Bot Simulator
- /api/bot/preview, /api/bot/history, /api/bot/clear, /api/bot/demo-order
- UI: /dashboard/bot

Printing
- Local receipt print from Kanban
- LocalStorage tracking of printed orders

-------------------------------------------------------------------------------
TENANT FEATURE FLAGS (KEY GATES)
-------------------------------------------------------------------------------

- orders, orders_move_status
- menu_manage, menu_upload_csv
- drivers, delivery
- appointments
- bot_simulator
- voice_assistant
- inbox
- reports, reports_tax
- reviews, reviews_list, reviews_optouts
- broadcasts, broadcasts_create, broadcasts_send, broadcasts_preview
- notifications_templates
- settings_access

-------------------------------------------------------------------------------
RISK AREAS AND INTEGRATION HOTSPOTS
-------------------------------------------------------------------------------

- Tenant isolation: X-Tenant-ID header on all /api routes.
- Webhooks: signature validation + idempotency (Stripe, WhatsApp).
- External providers: Uber/Wolt, ElevenLabs, GCS, payment gateways.
- State: Redis drafts and conversation state must be consistent with DB.
- Voice policy: link handling + max TTS characters.

-------------------------------------------------------------------------------
RELATED FILES (ENTRYPOINT REFS)
-------------------------------------------------------------------------------

Backend:
- backend/main.py
- backend/app/api/*.py
- backend/app/worker/processor.py
- backend/app/worker/reviews.py
- backend/app/worker/marketing.py

Frontend:
- frontend/src/App.tsx
- frontend/src/config/verticals.tsx
- frontend/src/features/*

