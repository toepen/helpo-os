import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from google.cloud import firestore
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail


ALLOWED_RECIPIENTS = {
    "info@hybits.io",
    "sales@gethelpo.ai",
}


class LeadPayload(BaseModel):
    locale: str = Field(..., pattern="^(de|id)$")
    vertical: str
    recipient: str
    name: str
    business: str
    whatsapp: str
    email: EmailStr
    city: Optional[str] = ""
    message: Optional[str] = ""
    page_url: Optional[str] = ""
    page_path: Optional[str] = ""
    utm_source: Optional[str] = ""
    utm_medium: Optional[str] = ""
    utm_campaign: Optional[str] = ""


app = FastAPI(title="Helpo Lead Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://gethelpo.ai",
        "https://www.gethelpo.ai",
        "https://id.gethelpo.ai",
        "http://localhost:5173",
        "http://localhost:4173",
    ],
    allow_credentials=False,
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["*"]
)


def _firestore_client():
    return firestore.Client()


def _send_email(payload: LeadPayload):
    api_key = os.getenv("SENDGRID_API_KEY")
    from_email = os.getenv("EMAIL_FROM", "noreply@gethelpo.ai")
    if not api_key:
        return

    subject = f"New lead ({payload.locale}/{payload.vertical})"
    content = (
        f"Name: {payload.name}\n"
        f"Business: {payload.business}\n"
        f"WhatsApp: {payload.whatsapp}\n"
        f"Email: {payload.email}\n"
        f"City: {payload.city}\n"
        f"Message: {payload.message}\n\n"
        f"Page: {payload.page_url}\n"
        f"UTM: {payload.utm_source} / {payload.utm_medium} / {payload.utm_campaign}\n"
    )

    message = Mail(
        from_email=from_email,
        to_emails=payload.recipient,
        subject=subject,
        plain_text_content=content,
    )

    client = SendGridAPIClient(api_key)
    client.send(message)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/lead")
async def create_lead(payload: LeadPayload, request: Request):
    if payload.recipient not in ALLOWED_RECIPIENTS:
        raise HTTPException(status_code=400, detail="Invalid recipient")

    doc = payload.model_dump()
    doc["created_at"] = datetime.now(timezone.utc).isoformat()
    doc["ip"] = request.headers.get("x-forwarded-for", request.client.host)
    collection = os.getenv("LEAD_COLLECTION", "landing_leads")

    try:
        client = _firestore_client()
        client.collection(collection).add(doc)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Failed to store lead") from exc

    try:
        _send_email(payload)
    except Exception:
        pass

    return {"status": "ok"}
