"""Map explicit imports to their defining Python files without running package code."""

import ast
import sys
from dataclasses import dataclass
from importlib.util import resolve_name

from .bindings import GUARDS, LOADERS, Bindings, paths
from .dynamic import request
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


class Imports(ast.NodeVisitor):
    def __init__(self, modules: Catalog, src: Source):
        self.modules = modules
        self.src = src
        self.rows = []
        self.scope = "top"
        self.names = Bindings()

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
            name = entry.name if entry.asname else entry.name.partition(".")[0]
            self.names.bind(entry.asname or name, paths(name))

    def _is_child(self, base, name):
        # Unknown symbols at the flat root must also be reported as unresolved.
        if base == "bsa" and name not in self.modules.exports and name != "*":
            return True
        return self.modules.public(base + "." + name) in self.modules

    def visit_ImportFrom(self, node):
        base = self.relative("." * node.level + (node.module or ""), node, self.src.package)
        for entry in node.names:
            child = base + "." + entry.name
            self.names.bind(entry.asname or entry.name, paths(child))
            self.record(child if self._is_child(base, entry.name) else base, entry)

    def visit_Assign(self, node):
        self.visit(node.value)
        for target in node.targets:
            self.visit(target)
            self.names.assign(target, node.value)

    def visit_AnnAssign(self, node):
        self.generic_visit(node)
        if node.value is not None:
            self.names.assign(node.target, node.value)

    def visit_NamedExpr(self, node):
        self.generic_visit(node)
        self.names.assign(node.target, node.value)

    def visit_AugAssign(self, node):
        self.generic_visit(node)
        self.names.assign(node.target)

    def visit_Delete(self, node):
        self.generic_visit(node)
        for target in node.targets:
            self.names.assign(target)

    def visit_For(self, node):
        self.visit(node.iter)
        before = self.names.copy()
        self.visit(node.target)
        self.names.assign(node.target)
        self._body(node.body, self.scope)
        self.names.include(before)  # the iterable can be empty
        self._body(node.orelse, self.scope)

    visit_AsyncFor = visit_For

    def visit_With(self, node):
        for item in node.items:
            self.visit(item.context_expr)
            if item.optional_vars:
                self.visit(item.optional_vars)
                self.names.assign(item.optional_vars)
        self._body(node.body, self.scope)

    visit_AsyncWith = visit_With

    def visit_ListComp(self, node):
        outer = self.names
        for index, loop in enumerate(node.generators):
            self.visit(loop.iter)
            if not index:
                self.names = outer.nested()
            self.names.assign(loop.target)
            self._body(loop.ifs, self.scope)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.names = outer

    visit_SetComp = visit_ListComp
    visit_DictComp = visit_ListComp
    visit_GeneratorExp = visit_ListComp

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
        guarded = self.names.resolve(test) <= GUARDS
        original = self.names.copy()
        self._body(node.body, "type" if guarded and not inverse else self.scope)
        positive, self.names = self.names, original
        self._body(node.orelse, "type" if guarded and inverse else self.scope)
        if not guarded:
            self.names.include(positive)
        elif inverse:
            self.names = positive

    def _definition(self, node, *, is_class):
        # Decorators, defaults, bases and annotations live in the defining scope.
        for _, value in ast.iter_fields(node):
            if value is node.body:
                continue
            if isinstance(value, ast.AST):
                self.visit(value)
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, ast.AST):
                        self.visit(item)
        outer = self.names
        self.names = outer.nested(is_class=is_class)
        if not is_class:
            self.names.arguments(node.args)
        scope = self.scope if is_class or self.scope == "type" else "local"
        self._body(node.body if isinstance(node.body, list) else [node.body], scope)
        self.names = outer
        if not isinstance(node, ast.Lambda):
            self.names.bind(node.name)

    def visit_FunctionDef(self, node):
        self._definition(node, is_class=False)

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_Lambda = visit_FunctionDef

    def visit_ClassDef(self, node):
        self._definition(node, is_class=True)

    def _dynamic(self, method, node):
        name, package, children = request(method, node, self.src.package)
        if name and name.startswith("."):
            name = self.relative(name, node, package) if package else None
        if not name:
            self.record(method, node, dynamic=True, origin="computed")
            return
        self.record(name, node, dynamic=True)
        if name.partition(".")[0] != "bsa":
            return
        for child in children:
            if child is None:
                self.record(method, node, dynamic=True, origin="computed")
            elif self._is_child(name, child):
                self.record(name + "." + child, node, dynamic=True)

    def visit_Call(self, node):
        for method in sorted(self.names.resolve(node.func) & LOADERS):
            self._dynamic(method, node)
        self.generic_visit(node)
