"""Map explicit imports to their defining Python files without running package code."""

import ast
import sys
from dataclasses import dataclass
from importlib.util import resolve_name

from .sources import Catalog, Source


@dataclass(frozen=True, order=True)
class Import:
    source: str
    target: str
    kind: str
    line: int
    origin: str
    dynamic: bool = False
    physical: bool = False
    symbol: str = ""

    def location(self, modules):
        return f"{modules[self.source].path}:{self.line}"


def _name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return _name(node.value) + "." + node.attr
    return ""


def _literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


class Imports(ast.NodeVisitor):
    def __init__(self, modules: Catalog, src: Source):
        self.modules = modules
        self.src = src
        self.rows = []
        self.scope = "top"
        self.aliases = {}

    def collect(self):
        self.visit(ast.parse(self.src.data, filename=self.src.path))
        return self.rows

    def record(self, target, node, *, dynamic=False, origin=None):
        explicit = target
        target = self.modules.public(target)
        head = target.partition(".")[0]
        if origin is None:
            if head == "bsa":
                origin = "internal" if target in self.modules else "unresolved"
            else:
                origin = "stdlib" if head in sys.stdlib_module_names else "third-party"
        self.rows.append(
            Import(
                self.src.name,
                target,
                self.scope,
                node.lineno,
                origin,
                dynamic,
                target != explicit,
                getattr(node, "name", ""),
            )
        )

    def relative(self, value, node, package):
        try:
            return resolve_name(value, package)
        except (ImportError, ValueError) as e:
            raise ValueError(f"{self.src.path}:{node.lineno}: invalid relative import {value!r}") from e

    def visit_Import(self, node):
        for entry in node.names:
            self.record(entry.name, entry)
            self.aliases[entry.asname or entry.name.split(".")[0]] = (
                entry.name if entry.asname else entry.name.split(".")[0]
            )

    def visit_ImportFrom(self, node):
        base = self.relative("." * node.level + (node.module or ""), node, self.src.package)
        for entry in node.names:
            child = base + "." + entry.name
            self.aliases[entry.asname or entry.name] = child
            # A non-module symbol belongs to the named module or package initializer.
            # A relative 'from . import x' can also mean a symbol defined in __init__.
            module = self.modules.public(child) in self.modules
            unknown = base == "bsa" and entry.name not in self.modules.exports and entry.name != "*"
            self.record(child if module or unknown else base, entry)

    def _qualname(self, node):
        head, sep, tail = _name(node).partition(".")
        return self.aliases.get(head, head) + sep + tail

    def _body(self, body, scope):
        saved = self.scope
        self.scope = scope
        for child in body:
            self.visit(child)
        self.scope = saved

    def visit_If(self, node):
        self.visit(node.test)
        inverse = isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not)
        test = node.test.operand if inverse else node.test
        guard = self._qualname(test) in ("typing.TYPE_CHECKING", "typing_extensions.TYPE_CHECKING")
        self._body(node.body, "type" if guard and not inverse else self.scope)
        self._body(node.orelse, "type" if guard and inverse else self.scope)

    def visit_FunctionDef(self, node):
        # Decorators, defaults and annotations live in the defining scope.
        for _, value in ast.iter_fields(node):
            if value is node.body:
                continue
            if isinstance(value, ast.AST):
                self.visit(value)
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, ast.AST):
                        self.visit(item)
        saved = self.aliases.copy()
        self._body(node.body, "type" if self.scope == "type" else "local")
        self.aliases = saved

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self.visit(node.args)
        self._body([node.body], "type" if self.scope == "type" else "local")

    def visit_ClassDef(self, node):
        saved = self.aliases.copy()
        self.generic_visit(node)
        self.aliases = saved

    def visit_Call(self, node):
        method = self._qualname(node.func)
        if method in ("importlib.import_module", "__import__", "builtins.__import__"):
            kwargs = {k.arg: k.value for k in node.keywords}
            first = node.args[0] if node.args else kwargs.get("name")
            name = _literal(first)
            if name and name.startswith(".") and method == "importlib.import_module":
                arg = node.args[1] if len(node.args) > 1 else kwargs.get("package")
                parent = self.src.package if _name(arg) == "__package__" else _literal(arg)
                name = self.relative(name, node, parent) if parent else None
            if name and not name.startswith("."):
                self.record(name, node, dynamic=True)
            else:
                self.record(method, node, dynamic=True, origin="computed")
        self.generic_visit(node)
