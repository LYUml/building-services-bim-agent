"""Select the same thermal scope for a new run and its read-only reconstruction."""

from . import bank_case, bank_domains
from .bank_balance import review as review, room_summary as room_summary, summary as summary
from .bank_requirements import validate as validate


one = bank_case.run


def run(out, rooms, banks, b, weather, exe):
    if bank_domains.enabled(b["simulation"]):
        return bank_domains.run(out, rooms, banks, b, weather, exe)
    return bank_case.run(out, rooms, banks, b, weather, exe)


def replay(d, rooms, units, b, safe):
    if bank_domains.enabled(b["simulation"]):
        return bank_domains.replay(d, rooms, units, b, safe)
    return bank_case.replay(d, rooms, units, b, safe)
