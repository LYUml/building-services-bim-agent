"""Track just the names that identify type guards and Python import functions."""

import ast
from dataclasses import dataclass, field

GUARDS = {"typing.TYPE_CHECKING", "typing_extensions.TYPE_CHECKING"}
LOADERS = {"importlib.import_module", "importlib.__import__", "builtins.__import__"}
ROOTS = {"typing", "typing_extensions", "builtins", "importlib"}
INTERESTING = ROOTS | LOADERS | GUARDS | {"builtins.getattr"}
OTHER = frozenset({""})
DEFAULTS = {
    "__import__": frozenset({"builtins.__import__"}),
    "__builtins__": frozenset({"builtins"}),
    "getattr": frozenset({"builtins.getattr"}),
}


def literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def paths(*names):
    return frozenset(name if name in INTERESTING else "" for name in names) or OTHER


@dataclass
class Bindings:
    # Values are possible paths. An empty string stands for any unrelated value.
    names: dict[str, frozenset[str]] = field(default_factory=dict)
    enclosing: dict[str, frozenset[str]] | None = None

    def nested(self, *, is_class=False):
        # Methods do not close over the surrounding class namespace.
        base = self.enclosing if self.enclosing is not None else self.names
        return Bindings(base.copy(), base if is_class else None)

    def copy(self):
        return Bindings(self.names.copy(), self.enclosing)

    def get(self, name):
        return self.names.get(name, DEFAULTS.get(name, OTHER))

    def bind(self, name, values=OTHER):
        if values == DEFAULTS.get(name, OTHER):
            self.names.pop(name, None)
        else:
            self.names[name] = values

    def include(self, branch):
        for name in self.names.keys() | branch.names.keys():
            self.bind(name, self.get(name) | branch.get(name))

    def arguments(self, args):
        for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg):
            if arg:
                self.bind(arg.arg)

    def assign(self, target, value=None):
        if isinstance(target, ast.Name):
            self.bind(target.id, self.resolve(value))
        elif isinstance(target, (ast.Tuple, ast.List)):
            paired = isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts)
            for i, part in enumerate(target.elts):
                self.assign(part, value.elts[i] if paired else None)
        elif isinstance(target, ast.Starred):
            self.assign(target.value)

    def resolve(self, node):
        if isinstance(node, ast.Name):
            return self.get(node.id)
        if isinstance(node, ast.Attribute):
            return self._attribute(node.value, node.attr)
        if isinstance(node, ast.IfExp):
            return self.resolve(node.body) | self.resolve(node.orelse)
        if isinstance(node, ast.NamedExpr):
            return self.resolve(node.value)
        if isinstance(node, ast.Call) and len(node.args) >= 2:
            if "builtins.getattr" in self.resolve(node.func):
                return self._attribute(node.args[0], literal(node.args[1]))
        if isinstance(node, ast.Subscript) and literal(node.slice) == "__import__":
            return self._attribute(node.value, "__import__")
        return OTHER

    def _attribute(self, base, name):
        return paths(*(f"{root}.{name}" for root in self.resolve(base)))
