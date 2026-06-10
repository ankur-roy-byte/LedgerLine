"""Flask extensions, instantiated unbound.

The extension objects are created here at import time but bound to an app only
inside ``create_app`` via ``ext.init_app(app)``. That decoupling is what lets
us spin up many independent app instances (one per test) without extensions
clinging to a single global app.
"""
from __future__ import annotations

from flask_jwt_extended import JWTManager
from flask_marshmallow import Marshmallow
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 declarative base shared by all infrastructure models."""


db = SQLAlchemy(model_class=Base)
migrate = Migrate()
jwt = JWTManager()
ma = Marshmallow()

# Limiter and CORS are configured in create_app (Phase 9) to keep their
# storage/origin wiring close to the app context.
