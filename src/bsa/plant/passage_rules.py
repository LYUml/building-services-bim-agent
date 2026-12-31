"""Validate declared transit permissions and the ordered chain of wall identities."""

from . import design_fields


def permitted(rule, origin, keys):
    design_fields.fields(rule, "rooms source")
    rooms = rule["rooms"]
    if not (
        isinstance(rooms, list)
        and rooms
        and all(isinstance(t, str) and t in keys for t in rooms)
        and len(set(rooms)) == len(rooms)
        and origin not in rooms
        and isinstance(rule["source"], str)
        and rule["source"].strip()
        and rule["source"].isprintable()
    ):
        raise ValueError("Identify permitted transit rooms and the basis at " + origin)


def validate(ref):
    design_fields.fields(ref, "room wall_guid", "via source")
    design_fields.identity(ref["room"])
    if not isinstance(ref["wall_guid"], str) or not ref["wall_guid"].strip():
        raise ValueError("Identify the surveyed exterior wall")
    if "via" not in ref and "source" not in ref:
        return
    steps = ref.get("via")
    if (
        not isinstance(steps, list)
        or not steps
        or not isinstance(ref.get("source"), str)
        or not ref["source"].strip()
        or not ref["source"].isprintable()
    ):
        raise ValueError("Give the source and ordered room crossings")
    seen = {ref["room"]}
    hosts = {ref["wall_guid"]}
    for step in steps:
        design_fields.fields(step, "room wall_guid")
        design_fields.identity(step["room"])
        wall = step["wall_guid"]
        if (
            not isinstance(wall, str)
            or not wall.strip()
            or wall in hosts
            or step["room"] in seen
        ):
            raise ValueError("Repeated or missing room or host on a service passage")
        seen.add(step["room"])
        hosts.add(wall)
