# Handwerk Vertical Spec (Triage and Trust)

This document defines the Handwerk (Crafts) vertical implementation as an
extension of the existing Helpo OS system. It avoids "blind booking" and
prioritizes triage, qualification, and trust.

-------------------------------------------------------------------------------
GOALS
-------------------------------------------------------------------------------
- Triage first: emergency vs general inquiry.
- Structured intake: category, object, description, photos, availability.
- Qualified request pipeline: request -> assessment -> offer -> schedule.
- Optional direct booking only for fixed-duration maintenance.
- Voice guard and WhatsApp voice note summaries for owners.
- Quotes and invoices are available but gated by feature flags.

-------------------------------------------------------------------------------
CORE FLOW (NO BLIND BOOKING)
-------------------------------------------------------------------------------
1) Inquiry (WhatsApp text or Flow launch)
2) Triage (Emergency vs General)
3) Intake (details + photos + time windows)
4) Assessment (AI or manual summary)
5) Offer / Estimation
6) Scheduling (appointment request)

Exception: Maintenance jobs may allow direct booking.

-------------------------------------------------------------------------------
DATA MODEL (NEW, HANDWERK MODULE)
-------------------------------------------------------------------------------
Request
- id (string, e.g. req_ab12)
- tenant_id
- customer_name, customer_phone, customer_phone_id (optional)
- address_json (street, zip, city, geo)
- category (string)       # e.g., "Sanitaer", "Heizung", "Elektro"
- object_type (string)    # e.g., "Boiler", "Toilette", "Sicherung"
- description (text)
- urgency (enum: EMERGENCY, HIGH, MEDIUM, LOW)
- status (enum)
- preferred_windows (array of strings)
- source (enum: WHATSAPP, FLOW, VOICE, WEB)
- created_at, updated_at
- emergency_flag (bool)
- summary_text (short triage summary)

RequestStatusHistory
- id
- request_id
- from_status, to_status
- note
- created_at, created_by

RequestAttachment
- id
- request_id
- media_url
- media_type (image/video/pdf)
- label (wide/close/label)
- created_at

Quote (gated)
- id, request_id
- line_items (json)
- total_cents, currency
- status (DRAFT, SENT, ACCEPTED, DECLINED)
- sent_at

Invoice (gated)
- id, request_id
- invoice_url
- status (OPEN, PAID, VOID)
- issued_at, paid_at

Status Enum (Request)
- NEW
- QUALIFYING
- OFFER_SENT
- SCHEDULED
- IN_PROGRESS
- DONE
- DECLINED
- ARCHIVED

-------------------------------------------------------------------------------
FEATURE FLAGS (GATING)
-------------------------------------------------------------------------------
- requests: enable Handwerk request module.
- quotes: enable quote generation and workflow.
- invoices: enable invoice generation and workflow.
- appointments: enable appointment request scheduling.
- voice_assistant: enable ElevenLabs phone agent.

-------------------------------------------------------------------------------
API CONTRACT (NEW ENDPOINTS)
-------------------------------------------------------------------------------
Public Intake (Flow/Web/WhatsApp)
POST /api/requests
Payload:
{
  "tenant_id": "mueller-sanitaer",
  "customer_name": "Anna Mueller",
  "customer_phone": "+491701234567",
  "category": "Sanitaer",
  "object_type": "Boiler",
  "description": "Leaking near bottom valve",
  "urgency": "HIGH",
  "preferred_windows": ["Tue AM", "Wed PM"],
  "source": "FLOW",
  "address_json": { "street": "...", "zip": "...", "city": "...", "lat": 52.4, "lng": 9.7 }
}

Owner Dashboard
GET /api/requests?status=NEW&limit=50
PATCH /api/requests/{id}
Payload:
{
  "status": "OFFER_SENT",
  "note": "Sent estimate by WhatsApp"
}

Attachments
POST /api/requests/{id}/attachments
FormData:
- file
- label (wide/close/label)

Quotes (gated)
POST /api/requests/{id}/quotes
PATCH /api/requests/{id}/quotes/{quote_id}

Invoices (gated)
POST /api/requests/{id}/invoices
PATCH /api/requests/{id}/invoices/{invoice_id}

-------------------------------------------------------------------------------
WHATSAPP FLOW INTEGRATION
-------------------------------------------------------------------------------
Flow endpoint already exists:
- POST /api/wa-flow/{waba_id}

Add new flow:
- docs/whatsapp-flows/handwerk-triage-flow.v7.3.json

Data exchange actions:
- triage_started
- emergency_reported
- request_intake
- request_photos
- request_availability
- request_confirm

Mapping rules:
- "emergency_reported" -> create Request with emergency_flag = true
  and status = QUALIFYING; notify owner immediately.
- "request_intake" -> upsert draft Request (status NEW)
- "request_photos" -> attach media IDs for follow-up upload
- "request_confirm" -> finalize Request and notify owner

Fallback:
- If PhotoPicker is not supported, the flow sends a message asking
  the customer to send 3 photos in the chat.

-------------------------------------------------------------------------------
VOICE (ELEVENLABS) + WHATSAPP VOICE NOTES
-------------------------------------------------------------------------------
ElevenLabs phone agent remains the provider.
Add new tool endpoints:
- /webhooks/elevenlabs/intake
- /webhooks/elevenlabs/photo-request
- /webhooks/elevenlabs/callback-request

Owner summaries:
- Generate a short summary and send as WhatsApp audio note.
- Prefer ElevenLabs TTS; keep OpenAI TTS as fallback until switched.

-------------------------------------------------------------------------------
ONBOARDING CHANGES (HANDWERK)
-------------------------------------------------------------------------------
- Include "photo_request" in tool_allowlist for Handwerk.
- Default appointment_mode = REQUEST.
- Enable voice_config.blueprint = HANDWERK.
- Keep consent_require_llm_voice = true.

-------------------------------------------------------------------------------
UI (HANDWERK DASHBOARD)
-------------------------------------------------------------------------------
- Replace placeholders with:
  - Requests Kanban (status columns)
  - Request detail drawer (photos, notes, actions)
  - Quick actions: "Offer", "Schedule", "Call", "Reject"
- Quotes/Invoices appear only when feature flags are enabled.

