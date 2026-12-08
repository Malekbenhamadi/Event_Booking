"""Configuration comes only from environment variables (no secrets in code)."""

import os


class ConfigError(RuntimeError):
    pass


def _bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _int(name, default):
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number")


def load_config(overrides=None):
    cfg = {
        "DATABASE_URL": os.environ.get("DATABASE_URL", "").strip(),
        "SECRET_KEY": os.environ.get("SECRET_KEY", "").strip(),
        # Empty = serve CSS/image from this app at /static.
        # Set to e.g. https://dxxxx.cloudfront.net to load them from CloudFront.
        "STATIC_BASE_URL": os.environ.get("STATIC_BASE_URL", "").strip().rstrip("/"),
        "MAX_TICKETS_PER_RESERVATION": _int("MAX_TICKETS_PER_RESERVATION", 5),
        # Set true when users reach the app over HTTPS (for example via an ALB).
        "COOKIE_SECURE": _bool("COOKIE_SECURE", False),
        "LOG_LEVEL": os.environ.get("LOG_LEVEL", "INFO").strip().upper(),
        "CSRF_MAX_AGE_SECONDS": _int("CSRF_MAX_AGE_SECONDS", 8 * 3600),
    }
    if overrides:
        cfg.update(overrides)

    if not cfg["DATABASE_URL"]:
        raise ConfigError("DATABASE_URL is not set (see .env.example)")
    key = cfg["SECRET_KEY"]
    if len(key) < 32 or key.upper().startswith("CHANGE_ME"):
        raise ConfigError(
            "SECRET_KEY must be at least 32 characters and not the placeholder. "
            "Generate one: python3 -c \"import secrets; print(secrets.token_hex(32))\""
        )
    if cfg["MAX_TICKETS_PER_RESERVATION"] < 1:
        raise ConfigError("MAX_TICKETS_PER_RESERVATION must be at least 1")
    return cfg
