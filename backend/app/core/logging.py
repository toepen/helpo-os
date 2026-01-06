"""
Cost-safe structured logging.

Goals:
- JSON logs so Cloud Logging parses fields.
- Trace correlation: carry trace_id if provided by Cloud Run/Tasks.
- Skip noisy endpoints (health checks) to stay under free tier.
"""
from __future__ import annotations

import json
import logging
import os
from contextvars import ContextVar
from typing import Iterable

trace_id_ctx: ContextVar[str | None] = ContextVar("trace_id", default=None)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:  # type: ignore[override]
        base = {
            "severity": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        reserved = {
            "name",
            "msg",
            "args",
            "levelname",
            "levelno",
            "pathname",
            "filename",
            "module",
            "exc_info",
            "exc_text",
            "stack_info",
            "lineno",
            "funcName",
            "created",
            "msecs",
            "relativeCreated",
            "thread",
            "threadName",
            "processName",
            "process",
        }
        for key, value in record.__dict__.items():
            if key in reserved or key in base:
                continue
            base[key] = value
        trace_id = getattr(record, "trace_id", None) or trace_id_ctx.get()
        if trace_id:
            # Cloud Logging trace format: projects/[PROJECT_ID]/traces/[TRACE_ID]
            project = os.getenv("GCP_PROJECT") or os.getenv("PROJECT_ID")
            if project:
                base["logging.googleapis.com/trace"] = f"projects/{project}/traces/{trace_id}"
            base["trace_id"] = trace_id
        if record.exc_info:
            base["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(base, ensure_ascii=False)


def configure_logging(skip_paths: Iterable[str] | None = None) -> list[str]:
    """
    Configure root logger to output JSON and return paths to skip logging.
    """
    logging.root.handlers = []
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    return list(skip_paths or [])


def set_trace(trace_id: str | None):
    if trace_id:
        trace_id_ctx.set(trace_id)
