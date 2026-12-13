import ast
from collections.abc import Iterator
from importlib.util import resolve_name
from pathlib import Path


class PythonSource:
    def __init__(self, path: Path, text: str) -> None:
        self.path = path
        self.text = text
        self.tree = ast.parse(text, filename=str(path))
        parts = path.with_suffix("").parts
        self.layers = parts[:-1] if parts[-1] == "__init__" else parts
        self.package = ".".join(parts[:-1])
        self.bindings: dict[str, str] = {}
        self.values: dict[str, ast.expr] = {}
        self.annotations: dict[str, ast.expr] = {}
        for node in self.nodes():
            for name, imported in self.imports(node):
                self.bindings[name] = imported
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                self.annotations[node.target.id] = node.annotation
                if node.value is not None:
                    self.values[node.target.id] = node.value
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        self.values[target.id] = node.value
            if isinstance(node, ast.arg) and node.annotation is not None:
                self.annotations[node.arg] = node.annotation

    def nodes(self) -> Iterator[ast.AST]:
        return ast.walk(self.tree)

    def imports(self, node: ast.AST) -> Iterator[tuple[str, str]]:
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                yield alias.asname or root, alias.name if alias.asname else root
        if isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            base = resolve_name(module, self.package) if node.level else module
            for alias in node.names:
                yield alias.asname or alias.name, f"{base}.{alias.name}"

    def imported_modules(self, node: ast.AST) -> Iterator[str]:
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        else:
            yield from (imported for _, imported in self.imports(node))

    def qualified(self, node: ast.AST, seen: frozenset[str] = frozenset()) -> str:
        if isinstance(node, ast.Attribute):
            return f"{self.qualified(node.value, seen)}.{node.attr}"
        if not isinstance(node, ast.Name):
            return ""
        if node.id in self.bindings:
            return self.bindings[node.id]
        value = self.values.get(node.id)
        if value is not None and node.id not in seen and isinstance(value, (ast.Name, ast.Attribute)):
            return self.qualified(value, seen | {node.id})
        return node.id

    def strings(self, node: ast.AST, seen: frozenset[str] = frozenset()) -> Iterator[str]:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value
        elif isinstance(node, ast.Name) and node.id not in seen and node.id in self.values:
            yield from self.strings(self.values[node.id], seen | {node.id})
        elif isinstance(node, (ast.JoinedStr, ast.FormattedValue, ast.BinOp)):
            for child in ast.iter_child_nodes(node):
                yield from self.strings(child, seen)


def under(name: str, *roots: str) -> bool:
    return any(name == root or name.startswith(f"{root}.") for root in roots)
