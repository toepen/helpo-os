"""
ASGI entrypoint helper so `uvicorn app.main:app` works.
It reuses the app defined in backend/main.py.
"""
import sys
from pathlib import Path

# Ensure backend directory is on path
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.append(str(BACKEND_DIR))

from main import app  # noqa: E402

__all__ = ["app"]
