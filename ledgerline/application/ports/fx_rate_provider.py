"""``IFxRateProvider`` port.

The rate is looked up at the moment a transfer is initiated and then captured in
the event stream. Once captured it is immutable — replaying the transfer always
uses the original rate. That is the audit story: "why was this rate used?" is
answerable from the events alone.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Protocol

from ledgerline.domain.value_objects import Currency


class IFxRateProvider(Protocol):
    def get_rate(self, from_currency: Currency, to_currency: Currency, at: datetime) -> Decimal:
        """Units of ``to_currency`` per one unit of ``from_currency``.

        Returns 1 for identical currencies. Raises ``FxRateNotFoundError`` if the
        pair is unknown.
        """
        ...
