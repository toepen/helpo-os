# Iteration 1 Summary and Open Issues

## What’s Done
- **Backend Architecture**
  - Base Alembic migration now creates full schema (tenants, users, customers, menus/items, orders/order_items with order_type and pickup time, tenant_settings with payment_config, modifiers, broadcasts, reviews, failed_events).
  - Firebase Admin initialization added; tokens verified via `verify_id_token`; `get_current_user`/`get_current_tenant_id` dependencies enforce tenant scope on core APIs (menu, onboarding, orders, broadcasts) and now refuse auto-provision or tenant mismatches. Stripe webhook checks tenant_id metadata before marking orders paid. Workers (processor, broadcast, reviews) require tenant_id from payload; broadcast validates campaign tenant.
  - Order flow: agent adds fulfillment choice (delivery vs pickup), captures pickup name/time; `finalize_order_state` now re-prices the cart from DB, hashes phone, upserts customer, creates pending order with order_type/pickup time, and fetches Stripe account ID. Payment link includes order/tenant metadata.
  - Cost-safe structured logging with trace correlation; health checks excluded from logs.
  - Orders API now returns items and delivery address JSON for dashboard consumption (selectinload).
  - Review scheduling on DELIVERED; review worker sends rating list; processor records ratings/unsubscribes and feedback via Redis mapping.
  - WhatsApp utilities include interactive buttons/lists, template sender; onboarding parser handles multi-page PDFs.
  - Payment triad config in tenant settings; alcohol tagging; menu item allergens/tags/notes.
  - PaymentStatus now stored as a Postgres enum (includes ON_HOLD); model aligned; Payment flow uses enum values consistently.
  - Environment examples added for backend/frontend, gitignore tightened to keep examples but ignore real secrets.
- **Frontend**
  - Firebase client auth (Google) with axios attaching ID token.
  - Dashboard layout with protected routes; Kanban fetches `/api/orders`, displays pickup time and addresses; menu manager edits allergens/tags/notes/is_alcohol; settings page with payment/alcohol toggles; menu import wizard integrated.
  - UI components for checkbox/textarea/sheet; auth scaffolding. Reviews page now supports rating filter and clearer opt-out expiry display.

## Current Issues / Gaps
- Auth/tenant mapping:
  - Tokens must carry `tenant_id`; Firebase Admin must be properly configured via service account env. Auto-provision is disabled; users must exist with matching tenant.
  - Ensure every endpoint/worker/webhook continues to validate tenant_id (review worker requires it; broadcast/processor/stripe validated).
- Fulfillment/pickup flow:
  - Pickup time capture in UI is missing; fulfillment/address transitions still basic; order_cart validation/pricing improved server-side but UX still needs polish.
- Stripe flow:
  - Webhook now validates metadata/tenant, records event id, and sets payment_status=PAID/order_status=NEW. Payment_status column added. Still need fuller state machine for failures/refunds.
  - Frontend blocks dragging unpaid orders into production columns; payment_status surfaced on cards.
  - PaymentStatus enum added in models for consistency; webhook handles more event types (failed/expired/refund/dispute/succeeded).
  - Refund/dispute fields added (refund_cents, disputed) to capture partial refunds and disputes.
  - Status downgrades not guarded (READY/DONE can be overwritten); ON_HOLD not surfaced in UI; payment_status is free-form String (no DB enum constraint).
  - Payment_status now enforced via DB enum; webhook guards status downgrades and handles ON_HOLD/dispute close; ON_HOLD column added to Kanban.
  - Notification phone lookup fixed to use stored customer_phone_id; Vite build warning relaxed via chunkSizeWarningLimit.
- Reviews:
  - Rating replies stored; feedback comments captured after low ratings with upsert. Richer UX still open.
  - Redis-only correlation/opt-out skip; no DB history; no paging/filtering in UI.
  - Reviews dashboard shows metrics; opt-outs list with expiry; history stored in Redis 7d.
- Broadcasts:
  - Fan-out queues tasks with tenant_id/phone; processor now sends templates directly and honors unsubscribe; opt-out UX still minimal.
  - Added frontend Broadcasts page and nav; placeholder opt-out list is exposed via /api/reports/reviews alongside reviews for UI.
  - Opt-outs cached (Redis) skip sends; API exposes them; UI banner reminds to include unsubscribe button.
  - Reviews/Opt-outs dashboard shows metrics (avg rating, counts, refunds, disputes) and opt-out entries.
  - Broadcast worker uses tenant_id as phone_id fallback; likely wrong WA phone; opt-outs fetched via Redis KEYS (O(N)).
  - Broadcast send endpoint added; worker now uses tenant whatsapp_phone_id; opt-outs cached with expiry surfaced in UI (still Redis/KEYS).
- Onboarding:
  - Added business_type enum + address fields for tenants (migration) and Pydantic schemas.
  - New `/api/onboarding/register` endpoint provisions tenant + owner user (sets Firebase custom claim).
  - Frontend onboarding page + auth flow redirects Firebase-authenticated but unprovisioned users to complete setup; useAuth now exposes isLoading/needsOnboarding.
- Schema:
  - Added price snapshot on order_items, review uniqueness, payment_status, webhook_events table for idempotency.
  - Payment status enum migration added; refund/dispute fields added.
- Frontend alignment:
  - Pickup time input, address/fulfillment polish, and consistent use of backend structures for items/addresses pending; auth alignment to real Firebase tenants in all environments (Firebase client guard added; .env examples documented).

## Next Steps
1) Finalize auth: remove auto-provision if desired; enforce tenant_id claim; ensure Firebase creds and claims are set in all environments. **Completed (tenant claim required, no auto-provision).**  
2) Add pickup time input/display; refine fulfillment/address flow; validate and price order_cart server-side. **Completed (UI inline time edit, server-side repricing in finalize_order_state).**  
3) Complete Stripe end-to-end (session metadata, webhook status updates, payment state machine). **Partially completed (metadata set; webhook covers pay/fail/refund/dispute with guards; payment_status still String, ON_HOLD not surfaced).**  
4) Implement broadcast send/unsubscribe and opt-out handling. **Completed (send endpoint, worker fan-out, unsubscribe + opt-out cache, UI).**  
5) Persist reviews/feedback fully and improve tool-calling for item detail lookups. **Partially completed (upsert ratings/comments; lookup_item_details tool wired; history persistence still pending).**

- ## TODO / Placeholders / Simplifications
- Agent/processor: Structured extraction now runs a lightweight parser; fulfillment/address UX still basic; history persisted in Redis (7d TTL) but not yet in DB.
- Orders API: pickup time now validates future (<=2 days) and aligns with opening_hours using tenant timezone; day-of-week ranges supported via regex rules (still no holiday/exceptions).
- Payment: State machine guarded; ON_HOLD supported; Stripe webhook blocks payment_status downgrade and now covers requires_action/refund failed/dispute reinstated; deeper dispute/refund policy still open.
- Stripe: Idempotent via webhook_events; state gating could still be tightened further.
- Broadcasts: Opt-out cache via Redis SCAN; WA phone_id passed; UI improved with audience/cost icons and scheduler input; preview endpoint/button added (first 50 recipients shown).
- Reviews: Opt-outs now persisted in DB with Redis TTL fallback; reviews endpoint paginates; frontend uses server paging.
- Local dev: Cloud SQL connector import is optional; DATABASE_URL required locally to avoid missing module errors.
- Firebase init: uses `_apps` guard; ensure firebase-admin is installed and credentials path/json set.
- Firebase init now detects non-service-account creds (e.g., Workload Identity external_account) and falls back to ADC instead of failing.
- Local DB bootstrap: added script `backend/scripts/bootstrap_local_db.py` to create user/db with a superuser URL (BOOTSTRAP_DB_URL) and documented DB_PASSWORD/BOOTSTRAP_DB_URL in .env.example.
- Dockerfile added for backend; init_db script renamed to `scripts/init_db.py` (use BOOTSTRAP_DB_URL + DB_USER/DB_PASSWORD/DB_NAME for local role/db creation). Docker-compose now uses a slim python image for alembic migrations (installs only alembic/asyncpg/sqlalchemy/pydantic/google-auth) with simple local creds (user/password/gastro). Drop the volume (`docker-compose down -v`) if old credentials linger.
- Reviews: Redis correlation only; server pagination added; opt-outs persisted in DB (last 30 days) with Redis TTL fallback.
- Frontend Kanban: ON_HOLD column added; blocks non-settled payments; bundle size warning reduced via manual chunks (still no full code-splitting strategy).
- Local dev UX: Added docker-compose for Postgres/Redis and DATABASE_URL override for the engine; Cloud Tasks enqueue bypasses to a local log in dev when WORKER_SERVICE_URL is unset.
