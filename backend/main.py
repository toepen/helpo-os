import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

import os

from app.api import auth, broadcasts, menu, onboarding, orders, webhooks, stripe_webhook
from app.core.security import init_firebase_app
from app.core.database import init_db
from app.worker import processor


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize Firebase Admin if credentials available
    cred_path = os.getenv("FIREBASE_CREDENTIALS_PATH")
    try:
        init_firebase_app(cred_path)
    except Exception:
        # In non-auth modes or local dev without creds, continue; endpoints requiring auth will fail accordingly.
        pass
    # Startup: Init DB (if needed)
    # await init_db()
    yield
    # Shutdown logic


app = FastAPI(lifespan=lifespan, title="GastroDirect")

# Mode Selection
MODE = os.getenv("MODE", "API")  # 'API' or 'WORKER'

if MODE == "API":
    app.include_router(webhooks.router, prefix="/webhooks", tags=["Webhooks"])
    app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
    app.include_router(stripe_webhook.router, tags=["Stripe"])
    app.include_router(orders.router, prefix="/api/orders", tags=["Orders"])
    app.include_router(menu.router, prefix="/api/menu", tags=["Menu"])
    app.include_router(onboarding.router, prefix="/api/onboarding", tags=["Onboarding"])
    app.include_router(broadcasts.router, prefix="/api/broadcasts", tags=["Broadcasts"])
elif MODE == "WORKER":
    app.include_router(processor.router, prefix="/worker", tags=["Worker"])
else:
    # Local Dev: Include both
    app.include_router(webhooks.router)
    app.include_router(processor.router)


@app.get("/health")
def health_check():
    return {"status": "healthy", "mode": MODE}
