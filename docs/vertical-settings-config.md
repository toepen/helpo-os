# Vertical Settings + Feature Flags

This repo now drives settings visibility and feature flags by vertical (gastro, handwerk, fahrschule).
The goal: no mixed settings in the UI and no cross-vertical flags stored in the backend.

## High-level flow

```
Tenant.business_type
        |
        v
Frontend settings config (tabs + sections + flags)
        |
        v
Settings form renders only allowed blocks
        |
        v
Feature flags payload is filtered
        |
        v
Backend filters + persists allowed keys only
```

## Frontend config

File: `frontend/src/config/settings-config.ts`

- `tabs`: which settings tabs appear per vertical
- `sectionsByTab`: which UI blocks render inside a tab
- `featureFlags`: which module flags are visible in the Features tab
- `allowedFeatureFlags`: which keys are allowed to be sent to the API

Feature flag metadata:
`frontend/src/config/feature-flags.ts`

- label/description/category
- vertical allowlist per flag

### Add a new vertical (frontend)

1) Add the vertical ID in `frontend/src/config/verticals.tsx`.
2) Add a settings config entry in `frontend/src/config/settings-config.ts`:
   - tabs
   - sectionsByTab
   - featureFlags
   - allowedFeatureFlags
3) Update `frontend/src/config/feature-flags.ts` for any new flags or vertical visibility.

## Backend allowlist

File: `backend/app/core/vertical_config.py`

- `VERTICAL_FEATURE_FLAGS`: allowed feature flag keys per `BusinessType`
- `filter_feature_flags_for_business_type`: server-side enforcement

This filter is applied in:
- `backend/app/api/menu.py` when saving settings

### Add a new vertical (backend)

1) Add the new `BusinessType` in `backend/app/domain/models.py` if needed.
2) Extend `VERTICAL_FEATURE_FLAGS` in `backend/app/core/vertical_config.py`.

## Sections reference (frontend)

Tab: `general`
- `general_basic`: opening hours + FAQ link
- `general_payment_methods`: payment methods text
- `general_imprint`: legal address
- `general_whatsapp`: WhatsApp number + Cloud API connect
- `general_consent`: consent settings
- `general_delivery_fees`: minimum order + delivery fee
- `general_orders_archive`: auto-archive settings
- `general_ai_persona`: AI persona text
- `general_locale`: locale
- `general_reply_mode`: text/voice/both
- `general_vat`: VAT rate
- `general_printing`: printing setup

Tab: `payments`
- `payments_methods`: Stripe/PayPal/cash config

Tab: `delivery`
- `delivery_integration`: Uber/Wolt settings

Tab: `appointments`
- `appointments_config`: booking config

Tab: `handover`
- `handover_config`: emergency + owner summary settings

Tab: `branding`
- `branding_config`: theme + preview

Tab: `features`
- `feature_flags`: feature flags list
