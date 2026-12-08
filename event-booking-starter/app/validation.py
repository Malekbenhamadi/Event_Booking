"""Input validation for the reservation form (pure functions, easy to test)."""

import re

_QUANTITY_RE = re.compile(r"^[0-9]{1,3}$")  # ASCII digits only
_ALIAS_RE = re.compile(r"^[A-Za-z0-9 _.\-]*$")
ALIAS_MAX_LENGTH = 30


def validate_reservation(form, max_tickets):
    """Return (cleaned, errors). `form` is any mapping with .get().

    The alias is an OPTIONAL nickname. Do not use real names or emails.
    """
    errors = {}
    cleaned = {}

    raw_q = (form.get("quantity") or "").strip()
    if not _QUANTITY_RE.match(raw_q):
        errors["quantity"] = "Enter a whole number of tickets."
    else:
        q = int(raw_q)
        if q < 1 or q > max_tickets:
            errors["quantity"] = f"Choose between 1 and {max_tickets} tickets."
        else:
            cleaned["quantity"] = q

    alias = (form.get("alias") or "").strip()
    if len(alias) > ALIAS_MAX_LENGTH:
        errors["alias"] = f"Alias can be at most {ALIAS_MAX_LENGTH} characters."
    elif not _ALIAS_RE.match(alias):
        errors["alias"] = "Alias may only contain letters, digits, spaces, dot, dash and underscore."
    else:
        cleaned["alias"] = alias or None

    return cleaned, errors
