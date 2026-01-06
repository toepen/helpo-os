# WhatsApp Flow Endpoint (Tenant-Owned WABA)

This system uses a tenant-owned WABA model. Each tenant connects their own
WhatsApp Business Account (WABA) + phone number. The Flow data endpoint is
secured per WABA with its own RSA keypair.

## Why per-WABA keys

- Separation by tenant (GDPR-friendly)
- Key rotation per tenant/WABA without affecting others
- Recommended by Meta for solution partners managing multiple businesses

## Onboarding flow (high level)

1) Tenant connects their WABA + phone number.
2) Generate RSA keypair for that WABA (private key stays server-side).
3) Upload the public key to Meta (Flow endpoint security).
4) Save public key ID + status.
5) Set the Flow data endpoint URL to:
   `https://<your-host>/api/wa-flow/<WABA_ID>`

Flow token convention (dev):
- Use `tenant_id` as the flow_token (or `tenant:<tenant_id>`).
- The endpoint extracts tenant_id from flow_token if not provided in data.

## Flow data endpoint

Endpoint:
- `POST /api/wa-flow/{waba_id}`

Encryption:
- Request body includes `encrypted_aes_key`, `encrypted_flow_data`, `initial_vector`.
- Decrypt AES key with RSA (OAEP SHA-256).
- Decrypt payload with AES-GCM.
- Encrypt response with the same AES key + IV and return base64.

Response rules:
- Normal: `{"screen": "<SCREEN>", "data": { ... }}`
- Error: include `data.error_message` to show a snackbar.
- Completion: return screen `"SUCCESS"` with `extension_message_response.params`.

## Data exchange (current plan)

We use data_exchange for:
- MENU list (NavigationList items with base64 images)
- ADDRESS validation (delivery radius)
- PAYMENT (cash vs online, checkout_url generation)

Existing backend endpoints reused:
- `GET /api/shop/{tenant_id}` (menu data)
- `POST /api/shop/validate-address` (delivery radius check)
- `POST /api/shop/submit` (cash orders)
- `POST /api/shop/checkout` (online payment)

## Key management (dev)

Dev keys are stored in a local directory (configurable):
- `FLOW_KEYS_DIR=./storage/flow_keys`

Each WABA has:
- Private key file (PKCS8 PEM)
- Public key PEM (stored in DB)
- Meta public key ID (stored in DB)

For production, replace file storage with a secret manager and store only
the secret reference in DB.

### Dev key generation helper

Use `app/core/wa_flow_keys.py`:

```python
from app.core.wa_flow_keys import generate_waba_keypair

private_path, public_pem = generate_waba_keypair("waba_123")
```

Persist `private_path` + `public_pem` in `whatsapp_flow_keys`.
