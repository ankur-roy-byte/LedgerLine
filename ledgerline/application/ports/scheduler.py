"""``IScheduler`` port — "run this command at this time".

Aggregates/sagas call ``schedule`` within their unit of work; a separate
dispatcher worker claims due commands and runs them through the command bus.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol


class IScheduler(Protocol):
    def schedule(self, command_type: str, payload: dict[str, Any], at: datetime) -> None:
        """Enqueue ``command_type`` (with JSON-serializable ``payload``) for ``at``."""
        ...
