"""Normalize room labels for matching while preserving original values.

Room label extraction and translation adapted from ifc2plan's ifc_processor.py,
get_room_name_original and get_room_type. Copyright (c) 2024 Burak Yildiz,
(c) 2026 Data Refinery Lab. MIT. See ifc2plan.LICENSE and upstream.json.
"""

import unicodedata


def names(element, rel):
    """Preserve conflicting source values for the brief to resolve."""
    reference = rel.get_pset(element, "Pset_SpaceCommon", "Reference")
    return {
        k: str(v).strip()
        for k, v in (
            ("Pset_SpaceCommon.Reference", reference),
            ("LongName", element.LongName),
            ("ObjectType", element.ObjectType),
        )
        if v is not None and str(v).strip()
    }


def normal(value):
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())
