"""Stateless CSRF protection (signed double-submit cookie).

How it works:
  1. When the booking form is shown, the server creates a token
     "<random>.<timestamp>.<HMAC signature>" using SECRET_KEY.
  2. The same token is put in a cookie AND in a hidden form field.
  3. On POST the server accepts the request only if cookie == form field AND the
     signature is valid and not too old.

No server-side session or shared storage is needed, so any EC2 instance can
verify a token created by another one, as long as they share SECRET_KEY.
"""

import hashlib
import hmac
import secrets
import time


def _sign(secret, payload):
    return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def generate_csrf_token(secret, now=None):
    ts = int(time.time() if now is None else now)
    payload = f"{secrets.token_urlsafe(16)}.{ts}"
    return f"{payload}.{_sign(secret, payload)}"


def is_token_valid(secret, token, max_age, now=None):
    """True if the token has a correct signature and is not expired."""
    if not token or not isinstance(token, str):
        return False
    parts = token.split(".")
    if len(parts) != 3:
        return False
    payload = parts[0] + "." + parts[1]
    expected = _sign(secret, payload)
    if not hmac.compare_digest(expected.encode("utf-8"), parts[2].encode("utf-8")):
        return False
    try:
        ts = int(parts[1])
    except ValueError:
        return False
    age = (time.time() if now is None else now) - ts
    return 0 <= age <= max_age


def verify_csrf(secret, cookie_token, form_token, max_age, now=None):
    if not cookie_token or not form_token:
        return False
    if not hmac.compare_digest(cookie_token.encode("utf-8"), form_token.encode("utf-8")):
        return False
    return is_token_valid(secret, form_token, max_age, now)
