# Helpo OS
Multi-tenant ordering, chatbot, and operations suite for restaurants and service businesses. Helpo OS combines a web shop, WhatsApp automation, driver dispatch, and voice AI in one platform.

## Product Features (User View)
- Web shop (menu, cart, checkout) optimized for WhatsApp webviews.
- WhatsApp bot (orders, FAQs, status, handover to humans).
- Order management (Kanban, live status, history, invoices).
- Change/cancel flow via order webview link.
- Live tracking (driver location + ETA).
- Driver operations (assignment, wallet/cash settlement, driver app).
- Menu management (items, categories, images).
- Reservations/appointments (link, request, instant).
- Payments (Cash, Stripe, PayPal).
- Delivery providers (Uber Direct, Wolt Drive).
- Reviews, reports, broadcasts (feature-flagged).
- Voice assistant (WhatsApp voice notes + ElevenLabs phone agent).

## Architecture (Dev View)
- Backend: FastAPI, SQLAlchemy (Postgres), Alembic, Redis.
- Frontend: React + Vite + Tailwind, React Query.
- AI: LangGraph + OpenAI (text), ElevenLabs (voice).
- Storage: GCS for menu images.
- Transport: WhatsApp, Web shop, Simulator.
- Multi-tenant: `tenant_settings` + feature flags + UI theme.

## Core Flows
### Order (Web)
1) Customer opens menu link.
2) Adds items and checks out.
3) Order created, WhatsApp confirmation sent.
4) Customer can manage order via `/s/{tenant}/order/{orderCode}?phone=...`.

### Change/Cancel
- Bot sends order management link.
- Webview allows change or cancel (if status allows).

### Tracking
- Driver shares location (web or native).
- Tracking page shows ETA + live location.
- Link: `/s/{tenant}/track/{orderCode}`.

## Setup (Local Dev)
### Backend
1) Create venv and install dependencies.
2) Configure env vars (see `.env.example`).
3) Run migrations.
4) Start API server.

### Frontend
1) `cd frontend`
2) `npm install`
3) `npm run dev`

### Redis
Required for history + state. Add Redis to docker-compose or use local Redis.

## Environment Variables
See `backend/.env.example`. Key vars:
- `DATABASE_URL`
- `REDIS_HOST`, `REDIS_PORT`
- `OPENAI_API_KEY`
- `GEMINI_API_KEY`
- `LLM_PROVIDER`, `LLM_MODEL`, `LLM_VISION_MODEL`, `LLM_TOOL_MODEL`
- `EMBEDDINGS_PROVIDER`, `EMBEDDINGS_MODEL`
- `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_ID`, `WHATSAPP_VERIFY_TOKEN`
- `ELEVENLABS_API_KEY`, `PUBLIC_API_BASE_URL`
- `PUBLIC_PRIVACY_URL` (optional fallback link in consent prompt)
- `GCS_BUCKET_NAME`
- `GCS_BUCKET_NAME_EU`, `GCS_BUCKET_NAME_ID` (optional regional buckets)
- `LOG_REQUESTS` (set `false` to reduce API request logs)

## PDF Menu Import (Poppler)
PDF parsing uses `pdf2image`, which requires the Poppler CLI tools.
- Local (macOS): `brew install poppler`
- Local (Ubuntu/Debian): `sudo apt-get install poppler-utils`
- Production: ensure Poppler is included in the container/image (see `backend/Dockerfile`).

## Knowledge Base (OCR)
Image OCR for Knowledge Base documents uses Tesseract.
- Local (macOS): `brew install tesseract`
- Local (Ubuntu/Debian): `sudo apt-get install tesseract-ocr`
- Production: ensure Tesseract is included in the container/image (see `backend/Dockerfile`).

### Knowledge Base (LLM Vision Fallback)
Optional fallback that sends images to the LLM vision model when OCR fails.
- Enabled per upload in the UI (explicit opt-in).
- Do not enable if the file contains personal data.
- Uses `LLM_VISION_MODEL` and provider settings.

### Data Residency
Knowledge Base uploads are stored in regional buckets when configured:
- EU tenants use `GCS_BUCKET_NAME_EU` (fallback to `GCS_BUCKET_NAME`).
- Indonesian tenants use `GCS_BUCKET_NAME_ID` (fallback to `GCS_BUCKET_NAME`).
Region defaults to tenant locale (`id` => ID, otherwise EU) unless `tenant_settings.data_region` is set.

### Consent (GDPR)
Customer consent is requested on the first WhatsApp message (covers WhatsApp + AI text/voice/vision).
If consent is missing, the bot responds with a consent prompt and only the menu link.
Configure the privacy policy URL/version in Settings or during onboarding.

## Voice AI (Telefon-Assistent)
Two modes:
- WhatsApp voice notes (async).
- Phone calls (ElevenLabs Native).

### Default Voice Configuration
Stored in `tenant_settings.voice_config` (JSON). Defaults:
- provider: `WHATSAPP_ASYNC`
- enabled: `false`
- blueprint: `GASTRO`
- channel: `WHATSAPP_AUDIO`
- language: tenant locale or `de`
- policy: `only_if_voice_in`
- reply_mode: `TEXT`
- link_handling: `intro_then_link`
- max_tts_chars: `500`

### Blueprint Defaults
Defined in `backend/app/core/voice_blueprints.py`:
- `GASTRO`: `menu_link`, `reservation_request`, `order_status`, `handover`
- `HANDWERK`: `intake`, `photo_request`, `callback_request`, `handover`
- `FAHRSCHULE`: `course_info`, `booking_request`, `handover`
- `SERVICE`: `intake`, `callback_request`, `handover`

### ElevenLabs Native (Phone Agent)
Endpoints:
- `GET /api/voice/settings`
- `PATCH /api/voice/settings`
- `POST /api/voice/provision`
- `POST /webhooks/elevenlabs/*`

## Driver App
Routes:
- `/driver/login`
- `/driver/orders`
- `/driver/download`

### Driver Assignment Flow
Drivers receive assignments in three ways:
- **Dashboard Assign**: Owner assigns a driver on the order card (READY column). Driver sees it in the app.

## Docs
- Fallback mode & outage handling: `docs/fallback-mode.md`
- Test checklist: `docs/test-checklist.md`
- Seed data: `docs/seed-data.md`
- Reverse engineering: `docs/reverse-engineering.md`
- **WhatsApp Pager**: If enabled, a WhatsApp message is sent to the driver with a login link.
- **Tracking Link**: Customer gets a tracking link after driver assignment.

Driver app download:
- Android APK should be placed at `frontend/public/downloads/helpo-driver.apk`.
- iOS installs via TestFlight (requires Apple Developer account).

## Capacitor (Background GPS)
The driver app runs as web first, then can be wrapped for native GPS.

From `frontend/`:
- `npm run build`
- `npx cap add android`
- `npx cap add ios`
- `npx cap sync`

Helper scripts:
- `npm run cap:android`
- `npm run cap:ios`
- `npm run cap:sync`
- `npm run cap:apk`

### Android CLI Setup (macOS)
Run:
```bash
frontend/scripts/android-setup.sh
```
This installs Java 17 + Android SDK (platform-tools, build-tools, Android 34).

### Background GPS Permissions
Android (`android/app/src/main/AndroidManifest.xml`):
- `ACCESS_FINE_LOCATION`
- `ACCESS_COARSE_LOCATION`
- `ACCESS_BACKGROUND_LOCATION`
- `FOREGROUND_SERVICE`
- `FOREGROUND_SERVICE_LOCATION`

iOS (`ios/App/App/Info.plist`):
- `NSLocationWhenInUseUsageDescription`
- `NSLocationAlwaysUsageDescription`
- `NSLocationAlwaysAndWhenInUseUsageDescription`
- `UIBackgroundModes` includes `location`

## Feature Flags (tenant_settings.feature_flags)
Common flags:
- `orders`, `orders_move_status`
- `menu_manage`, `menu_upload_csv`
- `drivers`
- `delivery`
- `appointments`
- `bot_simulator`
- `voice_assistant`
- `inbox`
- `reports`, `reports_tax`
- `reviews`, `reviews_list`, `reviews_optouts`
- `broadcasts`, `broadcasts_create`
- `notifications_templates`

## Important URLs
- Web shop: `/s/:tenantId`
- Order management: `/s/:tenantId/order/:orderCode?phone=...`
- Tracking: `/s/:tenantId/track/:orderCode`
- Driver download: `/driver/download`

## Notes
- WhatsApp templates are DB-backed and seeded via onboarding.
- All module visibility is driven by feature flags and vertical config.
- Simulator mirrors WhatsApp behavior when `bot_simulator` is enabled.
