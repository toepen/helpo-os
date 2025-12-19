import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import auth, broadcasts, menu, onboarding, orders, webhooks, stripe_webhook, reports
from app.core.security import init_firebase_app
from app.core.database import init_db
from app.worker import processor
from app.core.logging import configure_logging, set_trace
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Request
import logging


skip_logs = configure_logging(skip_paths=["/health"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    cred_path = os.getenv("FIREBASE_CREDENTIALS_PATH")
    try:
        init_firebase_app(cred_path)
    except Exception:
        # In non-auth modes or local dev without creds, continue; endpoints requiring auth will fail accordingly.
        logging.getLogger("app").warning("Firebase init skipped or failed")
    # Startup: Init DB (if needed)
    # await init_db()
    yield
    # Shutdown logic


app = FastAPI(lifespan=lifespan, title="GastroDirect")

# Basic CORS for dashboard/API usage
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    path = request.url.path
    if path in skip_logs:
        return await call_next(request)
    trace_header = request.headers.get("X-Cloud-Trace-Context")
    trace_id = trace_header.split("/")[0] if trace_header else None
    set_trace(trace_id)
    logger = logging.getLogger("app.request")
    logger.info("request_start", extra={"trace_id": trace_id, "path": path, "method": request.method})
    response = await call_next(request)
    logger.info(
        "request_end",
        extra={"trace_id": trace_id, "path": path, "method": request.method, "status": response.status_code},
    )
    return response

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
    app.include_router(reports.router, prefix="/api/reports", tags=["Reports"])
elif MODE == "WORKER":
    app.include_router(processor.router, prefix="/worker", tags=["Worker"])
else:
    # Local Dev: Include both
    app.include_router(webhooks.router)
    app.include_router(processor.router)


@app.get("/health")
def health_check():
    return {"status": "healthy", "mode": MODE}
