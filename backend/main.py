import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import auth, broadcasts, menu, onboarding, orders, webhooks, stripe_webhook, reports, bot_preview, shop, notifications, appointments, delivery, drivers, inbox, voice, voice_tools, faq, knowledge, wa_flow, whatsapp_connect, requests
from app.core.security import init_firebase_app
from app.core.database import init_db
from app.worker import processor
from app.worker import requests as worker_requests
from app.core.logging import configure_logging, set_trace
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Request
import logging
from app.core.config import settings
from app.core.knowledge_cache import KnowledgeCache


skip_logs = configure_logging(skip_paths=["/health", "/api/inbox/stream"])
log_requests_enabled = os.getenv("LOG_REQUESTS", "true").lower() in {"1", "true", "yes"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    cred_path = settings.FIREBASE_CREDENTIALS_PATH or os.getenv("FIREBASE_CREDENTIALS_PATH")
    try:
        init_firebase_app(cred_path)
    except Exception as exc:
        logging.getLogger("app").warning(f"Firebase init skipped or failed: {exc}")
    if settings.KNOWLEDGE_WARMUP_ENABLED:
        try:
            cache = KnowledgeCache()
            warmed = await cache.warm_tenants(limit=settings.KNOWLEDGE_WARMUP_LIMIT)
            logging.getLogger("app").info("knowledge_cache_warmed", extra={"tenants": warmed})
        except Exception as exc:
            logging.getLogger("app").warning("knowledge_cache_warm_failed", extra={"error": str(exc)})
    # Startup: Init DB (if needed)
    # await init_db()
    yield
    # Shutdown logic


app = FastAPI(lifespan=lifespan, title="GastroDirect")

# Basic CORS for dashboard/API usage
origins_env = os.getenv("CORS_ALLOW_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
allow_origins = [origin.strip() for origin in origins_env.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if settings.STORAGE_DRIVER.lower() == "local":
    media_root = os.path.abspath(settings.MEDIA_ROOT)
    app.mount(settings.MEDIA_BASE_URL, StaticFiles(directory=media_root), name="media")


if log_requests_enabled:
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
    app.include_router(bot_preview.router, prefix="/api/bot", tags=["Bot Preview"])
    app.include_router(shop.router, prefix="/api", tags=["Shop"])
    app.include_router(notifications.router, prefix="/api", tags=["Notifications"])
    app.include_router(appointments.router, prefix="/api", tags=["Appointments"])
    app.include_router(delivery.router, prefix="/api", tags=["Delivery"])
    app.include_router(drivers.router, prefix="/api", tags=["Drivers"])
    app.include_router(inbox.router, prefix="/api", tags=["Inbox"])
    app.include_router(requests.router, prefix="/api", tags=["Requests"])
    app.include_router(faq.router, prefix="/api", tags=["FAQ"])
    app.include_router(knowledge.router, prefix="/api", tags=["Knowledge"])
    app.include_router(voice.router, prefix="/api", tags=["Voice"])
    app.include_router(voice_tools.router, prefix="/webhooks/elevenlabs", tags=["ElevenLabs Tools"])
    app.include_router(wa_flow.router, prefix="/api", tags=["WhatsApp Flow"])
    app.include_router(whatsapp_connect.router, prefix="/api", tags=["WhatsApp Connect"])
elif MODE == "WORKER":
    app.include_router(processor.router, prefix="/worker", tags=["Worker"])
    app.include_router(worker_requests.router, prefix="/worker", tags=["Worker Requests"])
else:
    # Local Dev: Include both
    app.include_router(webhooks.router)
    app.include_router(processor.router)
    app.include_router(worker_requests.router, prefix="/worker", tags=["Worker Requests"])
    app.include_router(shop.router, prefix="/api", tags=["Shop"])
    app.include_router(notifications.router, prefix="/api", tags=["Notifications"])
    app.include_router(appointments.router, prefix="/api", tags=["Appointments"])
    app.include_router(delivery.router, prefix="/api", tags=["Delivery"])
    app.include_router(drivers.router, prefix="/api", tags=["Drivers"])
    app.include_router(inbox.router, prefix="/api", tags=["Inbox"])
    app.include_router(requests.router, prefix="/api", tags=["Requests"])
    app.include_router(faq.router, prefix="/api", tags=["FAQ"])
    app.include_router(knowledge.router, prefix="/api", tags=["Knowledge"])
    app.include_router(voice.router, prefix="/api", tags=["Voice"])
    app.include_router(voice_tools.router, prefix="/webhooks/elevenlabs", tags=["ElevenLabs Tools"])
    app.include_router(wa_flow.router, prefix="/api", tags=["WhatsApp Flow"])
    app.include_router(whatsapp_connect.router, prefix="/api", tags=["WhatsApp Connect"])


@app.get("/health")
def health_check():
    return {"status": "healthy", "mode": MODE}
