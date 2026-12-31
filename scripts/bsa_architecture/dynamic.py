"""Resolve literal import requests. Leave an explicit finding for computed targets."""

import ast

from .bindings import literal


def _level(node):
    if node is None:
        return 0
    if isinstance(node, ast.Constant) and type(node.value) is int and node.value >= 0:
        return node.value
    return None


def _package(node, current):
    if isinstance(node, ast.Name) and node.id == "__package__":
        return current
    return literal(node)


def _caller(node, current):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "globals":
        return current
    if isinstance(node, ast.Dict):
        for key, value in zip(node.keys, node.values):
            if literal(key) == "__package__":
                return _package(value, current)
    return None


def request(method, call, package):
    """Return (module, package for relative resolution, fromlist).

    An unknown module or fromlist is distinct from an empty fromlist. The
    latter asks for no children even when the name is a package.
    """
    keywords = {k.arg: k.value for k in call.keywords}

    def arg(index, name):
        return call.args[index] if index < len(call.args) else keywords.get(name)

    name = literal(arg(0, "name"))
    if name is None:
        return None, None, ()
    if method == "importlib.import_module":
        return name, _package(arg(1, "package"), package), ()
    level = _level(arg(4, "level"))
    if level is None or name.startswith("."):
        return None, None, ()
    caller = _caller(arg(1, "globals"), package) if level else None
    if level and (not caller or level > caller.count(".") + 1):
        return None, None, ()
    members = arg(3, "fromlist")
    if isinstance(members, (ast.Tuple, ast.List)):
        children = tuple(literal(item) for item in members.elts)
    elif (members is None and None not in keywords) or (
        isinstance(members, ast.Constant) and members.value is None
    ):
        children = ()
    else:
        children = (None,)
    return "." * level + name, caller, children
