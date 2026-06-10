"""Marshmallow schemas — request validation and response shaping.

Deliberately standalone (not ``marshmallow-sqlalchemy`` auto-schemas): in an
event-sourced system there is no single ORM model that represents an account, so
schemas describe the *API contract* directly and stay decoupled from both the
domain aggregate and the projection tables.
"""
