import ast
from enum import Enum, auto

from tools.python_source import PythonSource


class NumericKind(Enum):
    UNKNOWN = auto()
    INTEGER = auto()
    EXACT = auto()


def numeric_kind(
    source: PythonSource, node: ast.expr, seen: frozenset[str] = frozenset()
) -> NumericKind:
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return NumericKind.INTEGER
    if isinstance(node, ast.UnaryOp):
        return numeric_kind(source, node.operand, seen)
    if isinstance(node, ast.Name) and node.id not in seen:
        annotation = source.annotations.get(node.id)
        if annotation is not None:
            return constructor_kind(source.qualified(annotation))
        value = source.values.get(node.id)
        if value is not None:
            return numeric_kind(source, value, seen | {node.id})
    if isinstance(node, ast.Call):
        return constructor_kind(source.qualified(node.func))
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
        left, right = (numeric_kind(source, operand, seen) for operand in (node.left, node.right))
        if NumericKind.UNKNOWN not in (left, right):
            if NumericKind.EXACT in (left, right):
                return NumericKind.EXACT
            if not isinstance(node.op, ast.Div):
                return NumericKind.INTEGER
    return NumericKind.UNKNOWN


def constructor_kind(name: str) -> NumericKind:
    if name in {"int", "builtins.int"}:
        return NumericKind.INTEGER
    if name in {"fractions.Fraction", "sympy.Integer", "sympy.Rational"}:
        return NumericKind.EXACT
    return NumericKind.UNKNOWN


def is_exact_division(source: PythonSource, node: ast.BinOp) -> bool:
    kinds = {numeric_kind(source, node.left), numeric_kind(source, node.right)}
    return NumericKind.UNKNOWN not in kinds and NumericKind.EXACT in kinds
