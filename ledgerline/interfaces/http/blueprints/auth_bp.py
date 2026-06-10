"""Auth blueprint — register/login, issuing JWTs.

Users live in a normal ``users`` table (this is plain CRUD, not event-sourced —
authentication is not part of the banking domain). The JWT carries the user's
role as a claim so ``@require_role`` can authorize without another DB hit.
"""
from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token
from werkzeug.security import check_password_hash, generate_password_hash

from ledgerline.errors import error_body
from ledgerline.extensions import db
from ledgerline.infrastructure.db.models import UserModel
from ledgerline.interfaces.http.decorators import rate_limit
from ledgerline.interfaces.http.schemas.accounts import LoginSchema, RegisterSchema

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.post("/register")
@rate_limit(limit=5, window=3600, scope="register")
def register():
    data = RegisterSchema().load(request.get_json(force=True))
    existing = db.session.query(UserModel).filter_by(email=data["email"]).first()
    if existing is not None:
        return jsonify(error_body("email_taken", "Email already registered")), 409
    user = UserModel(
        email=data["email"],
        password_hash=generate_password_hash(data["password"]),
        role="customer",
    )
    db.session.add(user)
    db.session.commit()
    return jsonify(id=str(user.id), email=user.email, role=user.role), 201


@auth_bp.post("/login")
@rate_limit(limit=10, window=60, scope="login")
def login():
    data = LoginSchema().load(request.get_json(force=True))
    user = db.session.query(UserModel).filter_by(email=data["email"]).first()
    if user is None or not check_password_hash(user.password_hash, data["password"]):
        return jsonify(error_body("invalid_credentials", "Bad email or password")), 401
    token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
    return jsonify(access_token=token), 200
