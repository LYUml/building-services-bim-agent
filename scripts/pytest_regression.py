"""Collect the complement of the durable unittest job, including mixed modules."""

import unittest


def pytest_collection_modifyitems(config, items):
    selected, durable = [], []
    for item in items:
        cls = getattr(item, "cls", None)
        if isinstance(cls, type) and issubclass(cls, unittest.TestCase):
            durable.append(item)
        else:
            selected.append(item)
    config.hook.pytest_deselected(items=durable)
    items[:] = selected
