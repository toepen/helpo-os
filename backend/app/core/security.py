import json
import os
import logging

from fastapi import HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.core.config import settings

try:
    from firebase_admin import auth, credentials, initialize_app, _apps  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    auth = None
    _apps = None

security = HTTPBearer()


# Initialize Firebase Admin SDK in main app startup (supply credentials file or env-based JSON).
def init_firebase_app(cred_path: str | None = None):
    if auth is None:
        raise RuntimeError("firebase-admin not installed")
    if _apps is not None and len(_apps):  # type: ignore
        return
    cred = None
    options = {}
    project_id = settings.dict().get("FIREBASE_PROJECT_ID") or os.getenv("FIREBASE_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
    if project_id:
        options["projectId"] = project_id
    try:
        if cred_path:
            if not os.path.exists(cred_path):
                raise FileNotFoundError(f"Firebase credentials file not found: {cred_path}")
            # Peek at JSON to decide whether to use Certificate or ADC (WIP external_account)
            with open(cred_path, "r") as fh:
                raw = json.load(fh)
            cred_type = raw.get("type")
            if cred_type == "service_account":
                cred = credentials.Certificate(raw)
            else:
                # For Workload Identity / external_account configs, fall back to ADC
                cred = credentials.ApplicationDefault()
        else:
            json_env = os.getenv("FIREBASE_CREDENTIALS_JSON")
            if json_env:
                raw = json.loads(json_env)
                if raw.get("type") == "service_account":
                    cred = credentials.Certificate(raw)
                else:
                    cred = credentials.ApplicationDefault()
            else:
                cred = credentials.ApplicationDefault()
        initialize_app(cred, options=options or None)
        logging.getLogger("app").info("Firebase initialized", extra={"project_id": project_id or "default"})
    except Exception as exc:
        # Surface clear message for misconfiguration; caller may choose to continue
        raise RuntimeError(f"Failed to init Firebase Admin: {exc}") from exc


async def get_current_user(creds: HTTPAuthorizationCredentials = Security(security)):
    """
    Validates Firebase Token and returns the User ID (uid).
    """
    if auth is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Auth not configured")

    token = creds.credentials
    try:
        decoded_token = auth.verify_id_token(token)
        uid = decoded_token["uid"]
        return uid
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication credentials")


# Shim for token verification (structure only); implement Firebase verification as needed.
async def verify_firebase_token(creds: HTTPAuthorizationCredentials = Security(security)):
    if auth is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Auth not configured")
    try:
        decoded = auth.verify_id_token(creds.credentials)
        return decoded
    except Exception:
        logging.getLogger("app").warning("Firebase token verification failed", exc_info=True)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication credentials")


async def verify_firebase_token_string(token: str):
    if auth is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Auth not configured")
    try:
        return auth.verify_id_token(token)
    except Exception:
        logging.getLogger("app").warning("Firebase token verification failed", exc_info=True)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication credentials")
