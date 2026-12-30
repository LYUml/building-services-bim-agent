"""Stable OSM record comparison. Keep reference identity while normalizing random handles."""

import re

_HANDLE = re.compile(r"\{[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\}")


def normalized(text):
    # Preserve every reference, including repeats. Fresh OpenStudio handles are random.
    handles = {}
    return _HANDLE.sub(lambda m: "{" + str(handles.setdefault(m[0], len(handles))) + "}", text)
