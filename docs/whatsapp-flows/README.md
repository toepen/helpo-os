# WhatsApp Flows (Collection)

Flow drafts for WhatsApp Business Platform (Cloud API).

- `gastro-menu-flow.v7.3.json`: Mini web shop flow (catalog → details → address → payment).
- `handwerk-triage-flow.v7.3.json`: Triage + intake flow (emergency vs general).
- `flow-endpoint.md`: Data endpoint + key management plan.

Note:
- These are **draft** flows and may require minor field name adjustments based on the
  exact WhatsApp Flow schema version in your Meta account.
- Data API endpoints should align with the live menu flow:
  - `GET /api/shop/{tenant_id}` (menu + pricing)
  - `POST /api/shop/validate-address` (delivery radius check)
  - `POST /api/shop/submit` (cash orders)
  - `POST /api/shop/checkout` (online payment)
- Flow endpoint:
  - `POST /api/wa-flow/{waba_id}` (encrypted data_exchange)
