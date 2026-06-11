"""LedgerLine application factory.

``create_app`` is the single composition root. Nothing in this package runs at
import time that needs an app — extensions are unbound (see ``extensions.py``)
and only become live when ``init_app`` is called here. That is what makes the
factory pattern worth the ceremony:

* tests build a fresh, fully isolated app per test with ``TestConfig``;
* CLI, gunicorn, and workers all call the same factory;
* there is no module-level global ``app`` for code to import and couple to.

Import discipline
-----------------
Every heavyweight import (Flask, SQLAlchemy, structlog, …) is performed *inside*
``create_app`` or its helpers — never at module top level. That way
``import ledgerline.domain.<x>`` does not drag in a single framework, and the
pure-domain test suite runs with nothing but pytest installed.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flask import Flask

    from ledgerline.config import Config

__all__ = ["create_app"]


def create_app(config_class: "type[Config] | None" = None) -> "Flask":
    from dotenv import load_dotenv
    from flask import Flask

    from ledgerline.config import resolve_config
    from ledgerline.errors import register_error_handlers
    from ledgerline.extensions import db, jwt, ma, migrate
    from ledgerline.logging import configure_logging, get_logger

    load_dotenv()
    app = Flask(__name__)
    app.config.from_object(config_class or resolve_config())

    configure_logging(json_logs=not app.debug, level="DEBUG" if app.debug else "INFO")

    # Fail fast in production rather than booting with default secrets.
    if not app.debug and not app.testing:
        from ledgerline.config import validate_production

        validate_production(app.config)

    # --- extensions ---
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    ma.init_app(app)

    # Import models so Migrate/Alembic see them on the metadata.
    from ledgerline.infrastructure.db import models  # noqa: F401

    _init_limiter(app)
    _init_cors(app)
    if not app.testing:
        from ledgerline.metrics import init_metrics

        init_metrics(app)

    # --- wiring ---
    _register_request_lifecycle(app)
    register_error_handlers(app)
    _register_blueprints(app)
    _register_cli(app)
    _register_core_routes(app)
    _build_container(app)

    get_logger("app").info("app_created", testing=app.testing)
    return app


def _init_limiter(app: "Flask") -> None:
    if app.config.get("RATELIMIT_ENABLED", True) is False:
        return
    try:
        from flask_limiter import Limiter
        from flask_limiter.util import get_remote_address

        app.extensions["limiter"] = Limiter(
            key_func=get_remote_address,
            app=app,
            storage_uri=app.config["RATELIMIT_STORAGE_URI"],
            default_limits=["1000 per hour"],
        )
    except Exception as exc:  # pragma: no cover - storage may be absent in dev
        from ledgerline.logging import get_logger

        get_logger("app").warning("limiter_disabled", error=str(exc))


def _init_cors(app: "Flask") -> None:
    try:
        from flask_cors import CORS

        CORS(app, origins=app.config.get("CORS_ORIGINS", "*"))
    except Exception as exc:  # pragma: no cover
        from ledgerline.logging import get_logger

        get_logger("app").warning("cors_disabled", error=str(exc))


def _register_request_lifecycle(app: "Flask") -> None:
    """Decorator-based request hooks, running inside the *request context*."""
    import uuid

    from flask import g, request

    from ledgerline.logging import correlation_id_var

    @app.before_request
    def _bind_correlation_id():
        cid = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        g.correlation_id = cid
        correlation_id_var.set(cid)

    @app.after_request
    def _finalize(response):
        cid = getattr(g, "correlation_id", None)
        if cid:
            response.headers["X-Correlation-ID"] = cid
        # Defensive HTTP security headers on every response.
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        if request.is_secure:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    @app.teardown_request
    def _clear_correlation_id(_exc):
        correlation_id_var.set(None)


def _register_blueprints(app: "Flask") -> None:
    from ledgerline.interfaces.http.blueprints.accounts_bp import accounts_bp
    from ledgerline.interfaces.http.blueprints.ai_bp import ai_bp
    from ledgerline.interfaces.http.blueprints.auth_bp import auth_bp
    from ledgerline.interfaces.http.blueprints.cards_bp import cards_bp
    from ledgerline.interfaces.http.blueprints.customers_bp import customers_bp
    from ledgerline.interfaces.http.blueprints.queries_bp import queries_bp
    from ledgerline.interfaces.http.blueprints.transactions_bp import transactions_bp
    from ledgerline.interfaces.http.blueprints.transfers_bp import transfers_bp

    for bp in (
        auth_bp,
        accounts_bp,
        customers_bp,
        cards_bp,
        transactions_bp,
        transfers_bp,
        queries_bp,
        ai_bp,
    ):
        app.register_blueprint(bp)


def _register_cli(app: "Flask") -> None:
    from ledgerline.cli.commands import register_cli

    register_cli(app)


def _register_core_routes(app: "Flask") -> None:
    from flask import current_app, g, jsonify, request

    @app.get("/health")
    def health():
        # Liveness only — deliberately does not touch DB/Redis so it stays fast
        # and does not flap when a dependency is briefly unavailable.
        return jsonify(status="ok", service="ledgerline")

    @app.get("/health/ready")
    def ready():
        # Readiness — checks the dependencies the app needs to serve traffic.
        from sqlalchemy import text

        from ledgerline.extensions import db

        checks: dict[str, str] = {}
        healthy = True
        try:
            db.session.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "error"
            healthy = False
        try:
            current_app.extensions["container"].redis.ping()
            checks["redis"] = "ok"
        except Exception:
            checks["redis"] = "error"
            healthy = False
        return jsonify(status="ready" if healthy else "degraded", checks=checks), (
            200 if healthy else 503
        )

    @app.get("/debug/context")
    def debug_context():
        """Demonstrates application context vs request context.

        ``current_app`` is bound by the *application context* (exists in CLI,
        workers, and tests too). ``request`` is bound by the *request context*
        (only while serving an HTTP request). Both are proxies onto whatever is
        on top of their respective stacks — which is how one process serves many
        apps/requests without globals colliding.
        """
        return jsonify(
            app_context={
                "app_name": current_app.name,
                "debug": current_app.debug,
            },
            request_context={
                "method": request.method,
                "path": request.path,
                "correlation_id": getattr(g, "correlation_id", None),
            },
        )


def _build_container(app: "Flask") -> None:
    """Attach the composition root (write/read service factories) to the app."""
    from ledgerline.container import Container

    app.extensions["container"] = Container(app)
