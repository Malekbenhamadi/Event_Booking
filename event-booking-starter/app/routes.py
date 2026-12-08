"""HTTP routes. No user sessions and no local files are used (stateless)."""

import re

from flask import (
    Blueprint,
    abort,
    current_app,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    url_for,
)

from . import db, security, validation

bp = Blueprint("main", __name__)

CSRF_COOKIE = "csrf_token"
CODE_RE = re.compile(r"^EVT-[0-9A-F]{10}$")


def _engine():
    return current_app.extensions["db_engine"]


def _render_detail(event, status=200, errors=None, values=None):
    cfg = current_app.config
    cookie_token = request.cookies.get(CSRF_COOKIE)
    if security.is_token_valid(cfg["SECRET_KEY"], cookie_token, cfg["CSRF_MAX_AGE_SECONDS"]):
        token = cookie_token
    else:
        token = security.generate_csrf_token(cfg["SECRET_KEY"])
    resp = make_response(
        render_template(
            "event_detail.html",
            event=event,
            errors=errors or {},
            values=values or {},
            csrf_token=token,
            max_tickets=cfg["MAX_TICKETS_PER_RESERVATION"],
        ),
        status,
    )
    resp.set_cookie(
        CSRF_COOKIE,
        token,
        max_age=cfg["CSRF_MAX_AGE_SECONDS"],
        httponly=True,
        samesite="Lax",
        secure=cfg["COOKIE_SECURE"],
    )
    resp.headers["Cache-Control"] = "private, no-store"
    return resp


@bp.get("/")
def index():
    with _engine().connect() as conn:
        events = db.list_events(conn)
    return render_template("events.html", events=events)


@bp.get("/events/<slug>")
def event_detail(slug):
    with _engine().connect() as conn:
        event = db.get_event(conn, slug)
    if event is None:
        abort(404)
    return _render_detail(event)


@bp.post("/events/<slug>/reserve")
def reserve(slug):
    cfg = current_app.config
    if not security.verify_csrf(
        cfg["SECRET_KEY"],
        request.cookies.get(CSRF_COOKIE),
        request.form.get("csrf_token"),
        cfg["CSRF_MAX_AGE_SECONDS"],
    ):
        current_app.logger.warning("csrf_rejected", extra={"event": "csrf_rejected"})
        return (
            render_template(
                "error.html",
                title="Form expired",
                message="Your form could not be verified. Go back, reload the event page and try again.",
            ),
            403,
        )

    with _engine().connect() as conn:
        event = db.get_event(conn, slug)
    if event is None:
        abort(404)

    cleaned, errors = validation.validate_reservation(request.form, cfg["MAX_TICKETS_PER_RESERVATION"])
    if errors:
        return _render_detail(event, 400, errors, request.form)

    try:
        code = db.reserve_tickets(_engine(), slug, cleaned["quantity"], cleaned["alias"])
    except db.EventNotFound:
        abort(404)
    except db.NotEnoughCapacity as exc:
        with _engine().connect() as conn:
            event = db.get_event(conn, slug)
        if exc.remaining == 0:
            msg = "Sorry, this event is sold out."
        else:
            msg = f"Only {exc.remaining} ticket(s) left. Choose a smaller number."
        return _render_detail(event, 409, {"quantity": msg}, request.form)

    current_app.logger.info(
        "reservation_created",
        extra={"event": "reservation_created", "event_slug": slug, "quantity": cleaned["quantity"]},
    )
    return redirect(url_for("main.confirmation", code=code), code=303)


@bp.get("/reservations/<code>")
def confirmation(code):
    if not CODE_RE.match(code):
        abort(404)
    with _engine().connect() as conn:
        reservation = db.get_reservation(conn, code)
    if reservation is None:
        abort(404)
    resp = make_response(render_template("confirmation.html", r=reservation))
    resp.headers["Cache-Control"] = "private, no-store"
    return resp


@bp.get("/healthz")
def healthz():
    """Liveness: the web process is up. Does NOT touch the database."""
    return jsonify(status="ok"), 200, {"Cache-Control": "no-store"}


@bp.get("/readyz")
def readyz():
    """Readiness: the database answers and both tables (events, reservations) exist."""
    try:
        db.check_ready(_engine())
    except Exception as exc:  # report the class name only, never connection details
        current_app.logger.warning("not_ready", extra={"event": type(exc).__name__})
        return jsonify(status="unavailable", database="down"), 503, {"Cache-Control": "no-store"}
    return jsonify(status="ok", database="up"), 200, {"Cache-Control": "no-store"}
