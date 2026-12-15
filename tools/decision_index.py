import argparse
import re
import sys
from datetime import date
from pathlib import Path

NEW_ID = r"DEC-I[1-9][0-9]*-[a-z0-9]+(?:-[a-z0-9]+)*"
RECORD_NAME = re.compile(rf"({NEW_ID})\.md")
RECORD_TITLE = re.compile(rf"# ({NEW_ID}) — (\S.*)")
HISTORICAL_TITLE = re.compile(r"### (DEC-[0-9]+) — (\S.*)")
RECORD_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
RECORD_LINK = re.compile(
    r"\[[^\[\]]+\]\(https://github\.com/nonvisual/knowdom/(issues|pull)/([1-9][0-9]*)\)"
)


def record_title(path: Path) -> tuple[str, str]:
    name = RECORD_NAME.fullmatch(path.name)
    if name is None or not path.is_file() or path.is_symlink():
        raise ValueError(f"{path}: expected a file named DEC-I<number>-<slug>.md")
    decision_id = name[1]
    lines = path.read_text(encoding="utf-8").splitlines()
    heading = RECORD_TITLE.fullmatch(lines[0].rstrip()) if lines else None
    if heading is None or heading[1] != decision_id:
        raise ValueError(f"{path}: expected heading '# {decision_id} — <title>' matching the filename")
    content = [line.strip() for line in lines[1:] if line.strip()]
    fields = [field.strip() for field in content[0].split("·")] if content else []
    if len(fields) < 3 or RECORD_DATE.fullmatch(fields[0]) is None:
        raise ValueError(f"{path}: expected metadata 'YYYY-MM-DD · Owner · [#issue](...)'")
    try:
        date.fromisoformat(fields[0])
    except ValueError as exc:
        raise ValueError(f"{path}: invalid decision date {fields[0]}") from exc
    if not fields[1] or RECORD_LINK.fullmatch(fields[1]):
        raise ValueError(f"{path}: missing decision owner")
    links = [RECORD_LINK.fullmatch(field) for field in fields[2:]]
    issue = decision_id.split("-", 2)[1][1:]
    if not all(links) or not any(link and (link[1] == "pull" or link[2] == issue) for link in links):
        raise ValueError(f"{path}: metadata must link to issue #{issue} or a related PR")
    if len(content) < 2:
        raise ValueError(f"{path}: missing decision text")
    if any(RECORD_TITLE.fullmatch(line) for line in content[1:]):
        raise ValueError(f"{path}: expected just one decision per file")
    return decision_id, heading[2]


def github_anchor(heading: str) -> str:
    return "".join(char for char in heading.lower() if char.isalnum() or char in " _-").replace(" ", "-")


def build_index(docs: Path) -> str:
    lines = ["# Decision index", "", "Generated from the decision records and historical log.",
             "", "## Issue-scoped decisions", ""]
    for path in sorted((docs / "decisions").iterdir()):
        decision_id, title = record_title(path)
        lines.append(f"- [{decision_id}](decisions/{path.name}) — {title}")

    log = docs / "09-decision-log.md"
    lines.extend(["", "## Historical decisions", ""])
    for line in log.read_text(encoding="utf-8").splitlines():
        heading = HISTORICAL_TITLE.fullmatch(line.rstrip())
        if heading:
            decision_id, title = heading.groups()
            anchor = github_anchor(f"{decision_id} — {title}")
            lines.append(f"- [{decision_id}]({log.name}#{anchor}) — {title}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate decision records and generate their Markdown index.")
    parser.add_argument("--check", action="store_true", help="Validate without emitting the index.")
    args = parser.parse_args()
    try:
        index = build_index(Path("docs"))
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if not args.check:
        print(index, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
