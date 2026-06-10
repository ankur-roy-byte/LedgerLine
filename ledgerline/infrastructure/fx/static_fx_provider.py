"""Static FX rate provider — implements ``IFxRateProvider``.

Reads a flat rate table (one rate per ordered pair) from YAML. Good enough for a
demo/integration; production would swap in a live provider behind the same port.
Missing direct pairs fall back to the inverse of the reverse pair.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from ledgerline.domain.exceptions import FxRateNotFoundError
from ledgerline.domain.value_objects import Currency


class StaticFxProvider:
    def __init__(self, rates: dict[str, dict[str, Decimal]]) -> None:
        # Normalize to upper-case currency codes → Decimal.
        self._rates: dict[str, dict[str, Decimal]] = {
            frm.upper(): {to.upper(): Decimal(str(rate)) for to, rate in tos.items()}
            for frm, tos in rates.items()
        }

    @classmethod
    def from_yaml(cls, path: str) -> "StaticFxProvider":
        import yaml  # imported lazily so the dict constructor needs no PyYAML

        with open(path, encoding="utf-8") as fh:
            return cls(yaml.safe_load(fh) or {})

    def get_rate(
        self, from_currency: Currency, to_currency: Currency, at: datetime | None = None
    ) -> Decimal:
        frm = Currency.parse(from_currency).value
        to = Currency.parse(to_currency).value
        if frm == to:
            return Decimal("1")
        direct = self._rates.get(frm, {}).get(to)
        if direct is not None:
            return direct
        inverse = self._rates.get(to, {}).get(frm)
        if inverse is not None and inverse != 0:
            return Decimal("1") / inverse
        raise FxRateNotFoundError(f"No FX rate for {frm}->{to}")
