"""Import closures for reusable components, enforced independently of the lock."""

import ast
from collections import defaultdict, deque
from dataclasses import dataclass
from functools import cached_property

from .bindings import literal


@dataclass(frozen=True)
class Boundary:
    """Name every internal member and any required external library explicitly."""

    label: str
    members: tuple[str, ...]
    libraries: tuple[str, ...] = ()

    @cached_property
    def surface(self):
        # A direct leaf import also executes each parent initializer.
        names = set()
        for member in self.members:
            while member:
                names.add(member)
                member = member.rpartition(".")[0]
        return frozenset(names)

    def violations(self, result):
        """Show the first hop leaving the closure, including local and type imports."""
        if not any(name in result.modules for name in self.members):
            return
        outgoing = defaultdict(list)
        for row in result.imports:
            if row.source in self.surface:
                outgoing[row.source].append(row)

        visited = set()
        for root in self.members:
            if root not in result.modules:
                continue
            queue = deque([(root, (root,))])
            while queue:
                name, path = queue.popleft()
                if name in visited:
                    continue
                visited.add(name)
                src = result.modules[name]
                for node in ast.walk(ast.parse(src.data, filename=src.path)):
                    if (
                        isinstance(node, ast.Name) and node.id == "__import__"
                        or isinstance(node, ast.Attribute) and node.attr == "__import__"
                        or isinstance(node, ast.alias) and node.name == "__import__"
                        or isinstance(node, ast.Subscript) and literal(node.slice) == "__import__"
                        or (
                            isinstance(node, ast.Call)
                            and isinstance(node.func, ast.Name)
                            and node.func.id == "getattr"
                            and len(node.args) >= 2
                            and literal(node.args[1]) == "__import__"
                        )
                    ):
                        yield f"{src.path}:{node.lineno} {self.label} boundary {name} references __import__"
                parent = name.rpartition(".")[0]
                if parent in result.modules:
                    queue.append((parent, (*path, parent)))
                for row in outgoing[name]:
                    head = row.target.partition(".")[0]
                    if row.origin == "stdlib" and head != "importlib":
                        continue
                    if row.origin == "third-party" and head in self.libraries:
                        continue
                    route = (*path, row.target)
                    if row.origin == "internal" and row.target in self.surface:
                        queue.append((row.target, route))
                    else:
                        yield (
                            f"{row.location(result.modules)} [{row.kind}] {self.label} boundary "
                            + " -> ".join(route)
                            + f" ({row.origin})"
                        )
