"""The domain layer — pure Python, zero framework imports.

This package may NOT import Flask, SQLAlchemy, Marshmallow, Redis, or any other
infrastructure library. That is the central architectural rule of LedgerLine.
It is what lets the business logic be unit-tested in milliseconds and outlive
any framework rewrite.
"""
