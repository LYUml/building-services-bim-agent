"""Independent schedule cross-check. Never round or change a design budget."""

from collections.abc import Mapping
from decimal import Context, Inexact
from fractions import Fraction
from math import isclose

from bsa.design_inputs import number
from .inputs import quantities


def amount(value):
    """Use the recorded base-ten value, without rounding to a currency subdivision."""
    number(value, "schedule amount")
    return Fraction(str(value))


def digits(value):
    """Exact decimal representation. Inputs and half widths have finite expansions."""
    if not isinstance(value, Fraction):
        raise ValueError("Expected an exact schedule amount")
    digits_needed = value.numerator.bit_length() + value.denominator.bit_length() + 1
    context = Context(prec=digits_needed, traps=[Inexact])
    return format(context.divide(value.numerator, value.denominator), "f")


class Installation:
    """Only the year-zero price component. Leave all discounted cash flows to PriceBook."""

    def __init__(self, book):
        self.reference = book.reference
        self.currency = book.currency
        self.rates = book.rates
        factors = book.book["scenarios"][book.reference]["item_factors"]
        self.basis = {k: (amount(rate["installed"]), amount(factors.get(k, 1))) for k, rate in self.rates.items()}

    def quote(self, bill, lengths, *, detail=False):
        """Match every calculated length to one actual bill entry, including its rate."""
        quantities(bill, self.rates)
        if not isinstance(lengths, Mapping):
            raise ValueError("Use a length mapping keyed by asset and rate")
        pending = dict(lengths)
        total = Fraction(0)
        lines = []
        for item in bill:
            asset, code = item["asset"], item["rate"]
            unit, recorded = item["unit"], item["quantity"]
            length = (asset, code) in pending
            if length:
                qty = pending.pop((asset, code))
                if (unit != "m" or not isinstance(qty, Fraction) or qty <= 0 or qty > 10**100
                        or not isclose(qty, recorded, rel_tol=0, abs_tol=1e-7)):
                    raise ValueError("Run length disagrees with the engineering bill for " + asset)
                digits(qty)  # Reject non-decimal schedules in both summary and detailed calculations.
            else:
                qty = amount(recorded)
            price, factor = self.basis[code]
            subtotal = qty * price * factor
            total += subtotal
            if detail:
                lines.append(dict(asset=asset, rate=code, unit=unit, recorded_quantity=recorded,
                                  basis="station_geometry" if length else "bill",
                                  quantity=digits(qty), installed_rate=digits(price), factor=digits(factor),
                                  subtotal=digits(subtotal)))
        if pending:
            raise ValueError("Unpriced run lengths in installation schedule")
        if detail:
            return dict(currency=self.currency, reference=self.reference, installed=digits(total), items=lines)
        return total
