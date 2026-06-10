"""Unit tests for the static FX provider (no infra needed)."""
from __future__ import annotations

from decimal import Decimal

import pytest

from ledgerline.domain.exceptions import FxRateNotFoundError
from ledgerline.domain.value_objects import Currency
from ledgerline.infrastructure.fx.static_fx_provider import StaticFxProvider


def _provider() -> StaticFxProvider:
    return StaticFxProvider({"USD": {"INR": "83.10"}})


def test_same_currency_is_one():
    assert _provider().get_rate(Currency.INR, Currency.INR, None) == Decimal("1")


def test_direct_rate():
    assert _provider().get_rate(Currency.USD, Currency.INR, None) == Decimal("83.10")


def test_inverse_rate_is_derived():
    rate = _provider().get_rate(Currency.INR, Currency.USD, None)
    assert rate == Decimal("1") / Decimal("83.10")


def test_unknown_pair_raises():
    with pytest.raises(FxRateNotFoundError):
        _provider().get_rate(Currency.EUR, Currency.GBP, None)
