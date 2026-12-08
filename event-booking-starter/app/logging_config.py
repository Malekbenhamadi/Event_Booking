"""Structured JSON logs on stdout (one JSON object per line).

Only a fixed list of extra fields is ever written, and exceptions are reduced to
their class name, so secrets, form values, query strings and error details cannot
leak into these logs by accident.
"""

import json
import logging
import sys
from datetime import datetime, timezone

EXTRA_KEYS = ("event", "exception_type", "method", "route", "status", "duration_ms", "quantity", "event_slug")


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in EXTRA_KEYS:
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info and record.exc_info[0] is not None:
            # Class name only: exception messages/tracebacks can contain SQL,
            # parameter values or connection details, so they are never logged.
            payload["exception_type"] = record.exc_info[0].__name__
        return json.dumps(payload, default=str)


def setup_logging(level="INFO"):
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_eb_handler", False):
            root.removeHandler(handler)
    handler = logging.StreamHandler(sys.stdout)
    handler._eb_handler = True
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(getattr(logging, level, logging.INFO))
