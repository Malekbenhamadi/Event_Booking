"""Event Booking starter app (learning project).

Flask is imported inside create_app() on purpose: manage.py and the database
tests can import app.db / app.config without needing the web framework.
"""

from datetime import timezone


def create_app(overrides=None):
    import time

    from flask import Flask, g, render_template, request, url_for
    from sqlalchemy.exc import SQLAlchemyError

    from . import db
    from .config import load_config
    from .logging_config import setup_logging

    cfg = load_config(overrides)
    setup_logging(cfg["LOG_LEVEL"])

    class QuietFlask(Flask):
        def log_exception(self, exc_info):
            # Flask's default message contains the real request path (which can
            # include a reservation code) and the traceback. Log a fixed message
            # and the exception class name only. The client still gets a 500 page.
            self.logger.error(
                "unhandled_exception",
                extra={"event": "unhandled_exception", "exception_type": exc_info[0].__name__},
            )

    app = QuietFlask(__name__)
    app.config.update(cfg)
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 3600  # static files are cacheable
    app.extensions["db_engine"] = db.create_db_engine(cfg["DATABASE_URL"])

    from .routes import bp

    app.register_blueprint(bp)

    @app.context_processor
    def inject_helpers():
        base = app.config["STATIC_BASE_URL"]

        def static_url(filename):
            # With STATIC_BASE_URL set (e.g. a CloudFront URL) assets load from
            # there; otherwise Flask serves them from /static.
            if base:
                return base + "/" + filename
            return url_for("static", filename=filename)

        return {"static_url": static_url}

    @app.template_filter("fmt_dt")
    def fmt_dt(value):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc)
        return value.strftime("%a %d %b %Y, %H:%M UTC")

    @app.before_request
    def start_timer():
        g.t0 = time.perf_counter()

    @app.after_request
    def after(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        t0 = getattr(g, "t0", None)
        rule = request.url_rule.rule if request.url_rule else "unmatched"
        # Log the route pattern, never the real path or query string.
        app.logger.log(
            10 if rule in ("/healthz", "/readyz") else 20,
            "request",
            extra={
                "method": request.method,
                "route": rule,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - t0) * 1000, 1) if t0 else None,
            },
        )
        return response

    @app.errorhandler(404)
    def not_found(_exc):
        return render_template("error.html", title="Not found", message="That page does not exist."), 404

    @app.errorhandler(SQLAlchemyError)
    def db_error(exc):
        app.logger.error("database_error", extra={"event": type(exc).__name__})
        return render_template(
            "error.html",
            title="Service unavailable",
            message="The database is not reachable or not initialised. Please try again shortly.",
        ), 503

    @app.errorhandler(500)
    def server_error(_exc):
        return render_template("error.html", title="Something went wrong", message="Unexpected error."), 500

    return app
