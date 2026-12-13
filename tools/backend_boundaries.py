import ast
import io
import re
import sys
import tokenize
from collections.abc import Iterator
from pathlib import Path

from tools.exact_math import is_exact_division
from tools.python_source import PythonSource, under

MODEL_SDKS = (
    "openai", "anthropic", "google.genai", "google.generativeai", "litellm",
    "mistralai", "cohere", "ollama", "replicate",
)
MODEL_ENDPOINT = re.compile(
    r"api\.(openai|anthropic|mistral|cohere|groq|together|x)\."
    r"|openai\.azure\.com|generativelanguage\.googleapis\.com|aiplatform\.googleapis\.com"
    r"|openrouter\.ai|/v1/(chat/completions|responses|messages)|:generateContent",
    re.IGNORECASE,
)
HTTP_METHODS = {"get", "post", "put", "patch", "send", "request", "urlopen", "stream", "Request"}
SQL_STATEMENT = re.compile(
    r"^\s*(?:SELECT|INSERT|UPDATE|DELETE|TRUNCATE|WITH|ALTER|DROP|CREATE|SET|CALL|DO|"
    r"GRANT|REVOKE|COPY)\b",
    re.IGNORECASE,
)
CORE_IO = (
    "os", "io", "socket", "ssl", "subprocess", "http", "urllib.request",
    "sqlite3", "tempfile", "shutil", "glob", "builtins.open", "builtins.input",
    "builtins.print", "importlib.import_module", "builtins.__import__",
)
CLOCK = {
    "datetime.datetime.now", "datetime.datetime.utcnow", "datetime.date.today",
    "time.time", "time.time_ns", "time.monotonic", "time.monotonic_ns",
    "time.perf_counter", "time.perf_counter_ns",
}
MODEL_FIX = "Use a provider method behind app.services.llm and call it through a service."
SQL_FIX = "Move raw SQL into a repository; call it through the service layer."
FLOAT_FIX = "Use Fraction, SymPy exact arithmetic, or integers for verdict math."
TYPE_FIX = "Use a concrete type and fix the error instead of suppressing type checking."

Diagnostic = tuple[int, str]


def import_diagnostics(source: PythonSource, node: ast.Import | ast.ImportFrom) -> Iterator[str]:
    module = ".".join(source.layers)
    for imported in source.imported_modules(node):
        if under(imported, *MODEL_SDKS) and not under(module, "app.services.llm"):
            yield MODEL_FIX
        if under(module, "app.core"):
            root = imported.split(".")[0]
            if not (root in sys.stdlib_module_names or under(imported, "app.core")):
                yield "Keep app.core pure: import only the standard library or other core modules."
            elif under(imported, *CORE_IO):
                yield "Keep IO out of app.core; inject the data it needs."
        if under(module, "app.services.llm", "app.services.grading", "app.taxonomy"):
            own_layer = ".".join(source.layers[:3 if source.layers[1] == "services" else 2])
            if under(imported, "app") and not under(
                imported, own_layer, "app.core", "app.schemas"
            ):
                yield f"Keep {own_layer} isolated: use its own modules, core, or schemas."
        if under(module, "app.api") and under(imported, "app.models", "app.services.llm", "app.db", "app.migrations"):
            yield "Keep API routers thin: call a service rather than importing a lower layer."
        if under(module, "app.services") and under(imported, "app.models", "app.db.models"):
            yield "Access models through a repository rather than from a service."
        if under(module, "app.repositories") and under(imported, "app.migrations"):
            yield "Repositories must not depend on migrations."
        if imported == "typing.Any" or imported == "typing_extensions.Any":
            yield TYPE_FIX


def call_diagnostics(source: PythonSource, call: ast.Call) -> Iterator[str]:
    name = source.qualified(call.func)
    method = name.rsplit(".", 1)[-1]
    module = ".".join(source.layers)
    arguments = [*call.args, *(keyword.value for keyword in call.keywords)]
    if not under(module, "app.services.llm") and method in HTTP_METHODS:
        if any(MODEL_ENDPOINT.search(value) for arg in arguments for value in source.strings(arg)):
            yield MODEL_FIX
    if not under(module, "app.services.llm") and name in {
        "importlib.import_module", "builtins.__import__", "__import__"
    } and any(under(value, *MODEL_SDKS) for arg in arguments for value in source.strings(arg)):
        yield MODEL_FIX
    if not under(module, "app.repositories", "app.db.repositories"):
        if (
            method == "exec_driver_sql"
            or (method == "text" and under(name, "sqlalchemy"))
            or name in {"psycopg.sql.SQL", "psycopg2.sql.SQL"}
        ):
            yield SQL_FIX
        elif method in {"execute", "executemany", "executescript"} and any(
            SQL_STATEMENT.match(value) for arg in arguments for value in source.strings(arg)
        ):
            yield SQL_FIX
    if under(module, "app.core", "app.services") and name in CLOCK:
        yield "Inject a Clock from the entry point instead of reading system time."
    if under(module, "app.core") and (
        under(name, *CORE_IO)
        or name in {"open", "input", "print", "__import__"}
        or method in {"read_text", "read_bytes", "write_text", "write_bytes", "iterdir", "unlink"}
    ):
        yield "Keep IO out of app.core; inject the data it needs."
    if (under(module, "app.core") or "generation" in source.layers) and under(
        name, "random", "secrets", "numpy.random", "uuid.uuid4", "uuid.uuid7"
    ):
        seed = call.args[0] if call.args else next(
            (keyword.value for keyword in call.keywords if keyword.arg == "x"), None
        )
        if name != "random.Random" or seed is None or (
            isinstance(seed, ast.Constant) and seed.value is None
        ):
            yield "Inject a seeded random.Random instead of using global or unseeded randomness."


def diagnostics(source: PythonSource) -> Iterator[Diagnostic]:
    for token in tokenize.generate_tokens(io.StringIO(source.text).readline):
        if token.type == tokenize.COMMENT and re.match(r"#\s*type:\s*ignore\b", token.string):
            yield token.start[0], TYPE_FIX
    exact = bool({"grading", "generation"} & set(source.layers[1:])) or under(
        ".".join(source.layers), "app.services.verification"
    )
    for node in source.nodes():
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for message in import_diagnostics(source, node):
                yield node.lineno, message
        if isinstance(node, ast.Call):
            for message in call_diagnostics(source, node):
                yield node.lineno, message
        if isinstance(node, ast.Attribute) and source.qualified(node) in {"typing.Any", "typing_extensions.Any"}:
            yield node.lineno, TYPE_FIX
        if exact and isinstance(node, ast.expr):
            if isinstance(node, ast.Constant) and isinstance(node.value, (float, complex)):
                yield node.lineno, FLOAT_FIX
            elif source.qualified(node) in {"float", "builtins.float", "sympy.Float"}:
                yield node.lineno, FLOAT_FIX
            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) and not is_exact_division(source, node):
                yield node.lineno, FLOAT_FIX
        if exact and isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Div):
            if not is_exact_division(source, ast.BinOp(left=node.target, op=ast.Div(), right=node.value)):
                yield node.lineno, FLOAT_FIX


def main() -> int:
    failed = False
    for path in sorted(Path("backend/app").rglob("*.py")):
        source = PythonSource(path.relative_to("backend"), path.read_text(encoding="utf-8"))
        for line, message in sorted(set(diagnostics(source))):
            print(f"{path}:{line}: {message}", file=sys.stderr)
            failed = True
    if not failed:
        print("Backend source boundaries passed.")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
