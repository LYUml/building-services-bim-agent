"""Cross-check scheduled lengths without converting geometry noise into a charge."""

from decimal import Decimal, Inexact
from fractions import Fraction
from types import SimpleNamespace

import pytest

from bsa.lifecycle.quotation import Installation, amount, digits


def _prices():
    return Installation(SimpleNamespace(
        currency="XTS", reference="base",
        rates={"pipe": dict(unit="m", installed=15.2)},
        book={"scenarios": {"base": {"item_factors": {"pipe": 1.05}}}},
    ))


def _line(name, length):
    return dict(asset=name, rate="pipe", unit="m", quantity=length)


def test_explicit_station_lengths_preserve_split_merge_and_order():
    prices = _prices()
    joined = [_line("run", 2.1500000000000004)]
    split = [_line("a", .1), _line("b", 2.05)]
    length = amount(3.4) - amount(1.25)
    lengths = {("run", "pipe"): length}
    expected = prices.quote(joined, lengths)
    assert prices.quote(split, {}) == prices.quote(split[::-1], {}) == expected
    assert prices.quote(joined, {}) > expected
    detail = prices.quote(joined, lengths, detail=True)
    assert Decimal(detail["installed"]) == Decimal("2.15") * Decimal("15.2") * Decimal("1.05")
    assert detail["installed"] == digits(expected) == detail["items"][0]["subtotal"]
    assert detail["items"][0]["recorded_quantity"] == joined[0]["quantity"]
    assert detail["items"][0]["basis"] == "station_geometry"
    assert digits(amount(1e-100)) == "0." + "0" * 99 + "1"


@pytest.mark.parametrize("schedule", [
    {("missing", "pipe"): amount(1)}, {("a", "other"): amount(1)},
    {("a", "pipe"): amount(1.01)}, {("a", "pipe"): 1.0}, [],
])
def test_inconsistent_takeoff_is_rejected(schedule):
    with pytest.raises(ValueError):
        _prices().quote([_line("a", 1)], schedule)


def test_no_silent_rounding_or_duplicate_charges():
    with pytest.raises(Inexact):
        _prices().quote([_line("a", 1 / 3)], {("a", "pipe"): Fraction(1, 3)})
    with pytest.raises(ValueError, match="Repeated"):
        _prices().quote([_line("a", 1)] * 2, {})
    with pytest.raises(ValueError, match="Unit mismatch"):
        _prices().quote([dict(_line("a", 1), unit="item")], {})
