# Helpo OS Test Checklist (Runnable)

This checklist is a runnable smoke test that hits key API paths.
It assumes the backend is running and the database is seeded.

-------------------------------------------------------------------------------
PREREQUISITES
-------------------------------------------------------------------------------

- Backend running (default): `http://localhost:8000`
- Valid Firebase token for an existing user
- Tenant ID that the token has access to
- Seed data (menu item at minimum)

-------------------------------------------------------------------------------
ENVIRONMENT VARIABLES
-------------------------------------------------------------------------------

Required:
- TENANT_ID
- FIREBASE_TOKEN

Optional:
- API_BASE_URL (default: http://localhost:8000)
- DRIVER_PIN (enables driver login test)

-------------------------------------------------------------------------------
RUN
-------------------------------------------------------------------------------

```
TENANT_ID=tenant_1 \
FIREBASE_TOKEN="YOUR_FIREBASE_JWT" \
API_BASE_URL="http://localhost:8000" \
scripts/run-test-checklist.sh
```

-------------------------------------------------------------------------------
WHAT IT DOES
-------------------------------------------------------------------------------

- Health check
- Auth /me
- Menu list (finds first item)
- Orders list
- Shop draft
- Shop checkout (cash)
- Shop order status
- Shop submit (cash)
- Tracking info (if order_code returned)
- Driver login (if DRIVER_PIN provided)

Failures stop the run and print the response body. A 403 is treated as a skip
because feature flags may be disabled in that tenant.

