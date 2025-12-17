import json
import os

from fastapi import HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

try:
    from firebase_admin import auth, credentials, initialize_app
except ImportError:  # pragma: no cover - optional dependency
    auth = None

security = HTTPBearer()


# Initialize Firebase Admin SDK in main app startup (supply credentials file or env-based JSON).
def init_firebase_app(cred_path: str | None = None):
    if auth is None:
        raise RuntimeError("firebase-admin not installed")
    if len(auth._apps):  # type: ignore
        return
    cred = None
    if cred_path:
        cred = credentials.Certificate(cred_path)
    else:
        json_env = os.getenv("FIREBASE_CREDENTIALS_JSON")
        if json_env:
            cred = credentials.Certificate(json.loads(json_env))
        else:
            cred = credentials.ApplicationDefault()
    initialize_app(cred)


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
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication credentials")
