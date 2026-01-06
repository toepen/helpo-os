# WhatsApp Connect (WABA)

This project supports per-tenant WhatsApp Cloud API connections. Each tenant stores:

- `tenants.whatsapp_phone_id` (Meta phone_number_id)
- `tenants.whatsapp_waba_id`

## Status & Update

- `GET /api/whatsapp/connect` returns current connection status.
- `POST /api/whatsapp/connect` saves the `phone_number_id` + optional `waba_id`.

If a tenant is not connected, outbound sends fall back to the global `WHATSAPP_PHONE_ID`.
We log a warning with `logger=app.whatsapp`.

## Recommended model (ISV + per-tenant WABA)

Goal: each tenant connects their own WABA via Meta Embedded Signup (no manual IDs).

User flow:

1. Owner clicks “WhatsApp verbinden”.
2. Meta Embedded Signup opens.
3. Owner logs in, selects/creates Business Manager + WABA + number.
4. Meta returns `phone_number_id` + `waba_id`.
5. Helpo saves IDs per tenant and sends via that tenant’s WABA.

This keeps GDPR responsibility with the tenant (controller), while Helpo acts as processor.

## Frontend

Settings → “WhatsApp Cloud API Verbindung” lets admins paste IDs and save.  
Optional meta signup link can be injected via:

```
VITE_WHATSAPP_EMBEDDED_SIGNUP_URL=
VITE_WHATSAPP_EMBEDDED_SIGNUP_ORIGINS=https://www.facebook.com,https://web.facebook.com
```

For onboarding, we accept IDs via Meta Embedded Signup `postMessage`. The app
listens for `phone_number_id` + `waba_id` and stores them on submit.

## Embedded Signup (JS SDK)

Preferred setup uses the Meta JS SDK (no manual URL needed):

```
VITE_META_APP_ID=
VITE_WABA_CONFIG_ID=
VITE_META_SDK_VERSION=v20.0
VITE_WHATSAPP_EMBEDDED_SIGNUP_ORIGINS=https://www.facebook.com,https://web.facebook.com
```

If `VITE_META_APP_ID` + `VITE_WABA_CONFIG_ID` are missing, the UI falls back to
`VITE_WHATSAPP_EMBEDDED_SIGNUP_URL`.

## WhatsApp prerequisites (to make it work)

Meta / Business setup:

- Meta Business Manager account for Helpo.
- WhatsApp product added to the Meta app.
- Embedded Signup enabled + config ID created.
- Domain allowlist set for your app (used by `postMessage`).
- App Review approved for WhatsApp permissions.
- Webhook URL configured for inbound messages.

Operational:

- Tenant must have (or create) a WhatsApp Business number during signup.
- For GDPR: collect tenant acceptance and link to their privacy policy.

## WhatsApp Review Process

1. Business Verification
Verify your business
Provide business information to help us confirm that your account belongs to a legitimate business or organization.
Approved
Approved

2. App Review

Review your app settings
Get your app ready to submit for App Review.
Review your app settings and make sure you have an app icon uploaded, your Privacy Policy URL, and an app category selected.
Record video documentation
In order to pass App Review, you need to submit video evidence of your capabilities to send messages and manage templates.
For the required whatsapp_business_messaging permission, record a video showing a message sending from your app to a WhatsApp number. The video should show your app sending the message, as well as the WhatsApp interface (either web or mobile app) receiving the same message.
For the required whatsapp_business_management permission, record a separate unique video of creating a message template.
Submit documentation for App Review
Get approval to access advanced permissions and features so that your can manage your clients' accounts and information.
App Review is the process that will grant you advanced access to the following permissions which are required to become a Tech Provider.
Advanced access to whatsapp_business_messaging will allow you to send messages for customers.
Advanced access to whatsapp_business_management allows you to onboard customers and manage their assets.
​
Tech Partner eligibility
Tech Partners get access to trainings and support, analytics reports, and can be listed as official Meta Partners.
Once you have reached the following criteria, you will become eligible to upgrade to a Tech Partner:
Greater than or equal to 2,500 WhatsApp messages per day (7-day average, including incoming and outgoing messages)
Greater than or equal to 10 monthly active customers.
Maintain a Quality metric of greater than or equal to 90%.
