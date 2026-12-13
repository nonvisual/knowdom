import io
import re
import sys
import tokenize
from collections.abc import Iterator
from pathlib import Path

SOURCE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".sh"}
SOURCE_DIRS = ("backend", "frontend/src", "frontend/tools", "tools")
GENERATED_DIRS = {"__pycache__", "dist", "node_modules", ".venv"}
SOURCE_LINE_LIMIT = 500
TODO = re.compile(r"\bTODO\b", re.IGNORECASE)
ISSUE_REFERENCE = re.compile(r"#\d+\b")


def source_paths(root: Path) -> Iterator[Path]:
    for folder in SOURCE_DIRS:
        for path in sorted((root / folder).rglob("*")):
            if not (set(path.parts) & GENERATED_DIRS) and path.suffix in SOURCE_SUFFIXES and path.is_file():
                yield path
    for path in sorted((root / "frontend").glob("*.mjs")):
        yield path


def source_candidates(path: Path) -> tuple[Path, ...]:
    if path.suffix == ".py" and path.stem.startswith("test_"):
        return (path.with_name(f"{path.stem.removeprefix('test_')}.py"),)
    if path.suffix != ".py" and path.stem.endswith((".test", ".spec")):
        stem = path.stem.rsplit(".", 1)[0]
        return tuple(path.with_name(f"{stem}{suffix}") for suffix in (path.suffix, ".ts", ".tsx"))
    return ()


def diagnostics(path: Path, text: str) -> Iterator[tuple[int, str]]:
    if len(text.splitlines()) > SOURCE_LINE_LIMIT:
        yield SOURCE_LINE_LIMIT + 1, "Split source files over 500 lines by responsibility."
    candidates = source_candidates(path)
    if candidates and not any(candidate.is_file() for candidate in candidates):
        yield 1, "Co-locate the test with its source module and use the same base filename."
    if path.suffix == ".py":
        for item in tokenize.generate_tokens(io.StringIO(text).readline):
            if item.type == tokenize.COMMENT and TODO.search(item.string) and not ISSUE_REFERENCE.search(item.string):
                yield item.start[0], "Add an issue reference such as TODO #123 or remove the TODO."
    elif not path.is_relative_to(Path("frontend/src")):
        for line, text_line in enumerate(text.splitlines(), start=1):
            comment = re.match(r"\s*(?://|/\*|\*|#)(.*)", text_line)
            if comment and TODO.search(comment[1]) and not ISSUE_REFERENCE.search(comment[1]):
                yield line, "Add an issue reference such as TODO #123 or remove the TODO."


def main() -> int:
    failed = False
    for path in source_paths(Path(".")):
        for line, message in diagnostics(path, path.read_text(encoding="utf-8")):
            print(f"{path}:{line}: {message}", file=sys.stderr)
            failed = True
    if not failed:
        print("Repository source hygiene passed.")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
