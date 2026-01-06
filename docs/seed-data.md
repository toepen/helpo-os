# Seed Data Script

This script inserts a minimal tenant, user, settings, menu items, order, driver,
and appointment for local testing.

-------------------------------------------------------------------------------
PREREQUISITES
-------------------------------------------------------------------------------

- Database is reachable using `DATABASE_URL` (same as backend config).
- Alembic migrations already applied.

-------------------------------------------------------------------------------
RUN
-------------------------------------------------------------------------------

From the repo root:

```
export DATABASE_URL="postgresql+asyncpg://user:pass@localhost:5432/helpo"
export TENANT_ID="tenant_1"
export TENANT_NAME="Test Tenant"
export USER_ID="user_1"
export USER_EMAIL="test@example.com"
export BUSINESS_TYPE="GASTRONOMY"
export DRIVER_PIN="1234"
export CUSTOMER_PHONE="SIMULATOR_001"

python backend/scripts/seed_data.py
```

-------------------------------------------------------------------------------
WHAT IT CREATES
-------------------------------------------------------------------------------

- Tenant, User, TenantUser membership
- TenantSettings with feature flags enabled
- Menu + 3 MenuItems
- Customer and a sample Order with items
- Driver with PIN
- Appointment in the future

