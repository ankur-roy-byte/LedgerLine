"""Gunicorn / Flask entry point.

    gunicorn "wsgi:app" -c docker/gunicorn.conf.py
    flask --app wsgi:app run
"""
from __future__ import annotations

from ledgerline import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
