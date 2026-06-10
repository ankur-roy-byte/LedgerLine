"""Interface-layer error wiring.

The actual mapping from domain failures to HTTP status codes lives in
``ledgerline.errors`` (registered once in the factory). This module simply
re-exports the registration hook and the JSON error-envelope helper so the HTTP
package has a local, discoverable home for them.
"""
from __future__ import annotations

from ledgerline.errors import error_body, register_error_handlers

__all__ = ["error_body", "register_error_handlers"]
