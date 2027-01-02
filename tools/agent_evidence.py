"""Prepare independent review with a live Verification snapshot and targeted proof."""

import argparse
import hashlib
import io
import json
import re
import struct
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

from tools.review_evidence import TEST_GROUPS, number, obj, records, require, sha, text
from tools.review_package import GitHub, load
from tools.reviewer_adapter import API, Request, Review, command_bytes, unique_fields
from tools.reviewer_test_evidence import PYTEST_ROW, TEST, named_evidence, safe_path

MAX_ARCHIVE = 128 * 1024 * 1024


def check_png(data: bytes, width: int, height: int) -> None:
    require(data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") and len(data) >= 33, "Invalid PNG header")
    actual = struct.unpack(">II", data[16:24])
    require(actual == (width, height), f"Expected {width}x{height}, found {actual[0]}x{actual[1]}")
    offset = 8
    pixels = False
    while offset + 12 <= len(data):
        size = int.from_bytes(data[offset:offset + 4])
        chunk = data[offset + 4:offset + 8]
        end = offset + 8 + size
        require(end + 4 <= len(data) and zlib.crc32(data[offset + 4:end]) == int.from_bytes(data[end:end + 4]),
                "Damaged PNG chunk")
        if chunk == b"IDAT" and size:
            pixels = True
        if chunk == b"IEND":
            require(size == 0 and pixels and end + 4 == len(data), "Incomplete PNG")
            return
        offset = end + 4
    raise ValueError("Missing PNG end")


def check_screens(gh: GitHub, package: dict[str, object], screens: list[str]) -> None:
    requests: dict[str, list[tuple[str, int, int]]] = {}
    for spec in screens:
        match = re.fullmatch(r"(F-\d{3}):([^:]+\.png):([1-9]\d*)x([1-9]\d*)", spec)
        if not match:
            raise ValueError("Use --screen F-013:path/file.png:390x844")
        requests.setdefault(match[1], []).append((safe_path(match[2]), int(match[3]), int(match[4])))
    for flow, targets in requests.items():
        name = f"{flow}-playwright-{package['head']}"
        found = [a for a in records(package["artifacts"]) if a["name"] == name]
        require(len(found) == 1, f"Missing or ambiguous {flow} artifact")
        artifact = found[0]
        size = number(artifact["size_in_bytes"])
        require(size <= MAX_ARCHIVE, "Artifact exceeds the 128 MiB inspection limit")
        endpoint = f"{API}/actions/artifacts/{number(artifact['id'])}/zip"
        data = command_bytes(["gh", "api", "--hostname", "github.com", endpoint], Path.cwd(), gh.env, size, timeout=60)
        require(len(data) == size and artifact.get("digest") == "sha256:" + hashlib.sha256(data).hexdigest(),
                "Artifact size or SHA-256 digest missing or mismatched")
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for path, width, height in targets:
                require(archive.namelist().count(path) == 1, f"Missing or ambiguous screenshot: {path}")
                entry = archive.getinfo(path)
                require(entry.file_size <= 16 * 1024 * 1024, "Screenshot exceeds 16 MiB")
                check_png(archive.read(entry), width, height)


def parent_test_rows(lines: list[str]) -> list[str]:
    """Reconcile pytest 9's verbose subtest output before checking parent test outcomes."""
    summary = re.compile(r"(=+ \d+ passed), (\d+) subtests? passed( in [\d.]+s)(?: \(\d+:\d\d:\d\d\))?( =+)")
    subtest = re.compile(r"(?:backend/\S+ )?SUBPASSED\(.*\) +\[\s*\d+%\]")
    count = sum(bool(subtest.fullmatch(line)) for line in lines)
    if not count:
        return lines
    result = []
    matched = 0
    for i, line in enumerate(lines):
        if match := summary.fullmatch(line):
            require(int(match[2]) == count, "Pytest subtest totals differ from the log")
            matched += 1
            line = match[1] + match[3] + match[4]
        if i + 1 < len(lines) and line.startswith("backend/") and line.endswith(" "):
            row = PYTEST_ROW.fullmatch(lines[i + 1])
            if row and row[1] == line.rstrip():
                continue
        if not subtest.fullmatch(line):
            result.append(line)
    require(matched == 1, "Missing or ambiguous pytest subtest summary")
    return result


def check_tests(review: Review, jobs: list[dict[str, object]], body: str, tests: list[str]) -> int:
    declarations = [line for line in body.splitlines() if line.startswith("Review-Test:")]
    for spec in tests:
        runner, sep, identity = spec.partition(":")
        require(bool(sep) and spec.isprintable(), "Use --test runner:full-test-id")
        line = f"Review-Test: {runner} {identity}"
        if line not in declarations:
            declarations.append(line)
    if not declarations:
        return 0
    group = "Non-browser tests" if any(job["name"] in TEST_GROUPS for job in jobs) else "Tests"
    selected = [job for job in jobs if job["name"] == group]
    require(len(selected) == 1, "Missing or ambiguous Python test job")
    _, messages = review.test_job_logs(selected)
    if any(line.split()[1:2] == ["pytest"] for line in declarations):
        messages[TEST] = parent_test_rows(messages[TEST])
    proof, _ = named_evidence("\n".join(declarations), (), set(), messages, review.source)
    return len(proof)


def prepare(args: argparse.Namespace) -> None:
    gh = GitHub()
    pr = number(args.pr)
    head = sha(args.head) if args.head else None
    previous = number(args.previous_comment) if args.previous_comment is not None else None
    package, jobs = load(gh, pr, head, previous)
    if args.action == "collect":
        require(not (args.package or args.test or args.screen), "Use validate for package, test or screen checks")
        print(json.dumps(package, indent=2))
        return
    if args.package:
        saved = json.loads(Path(args.package).read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
        require(saved == package, "Package differs from current PR or Verification evidence; collect again")
    target = Request(pr=pr, head=sha(package["head"]), run=number(package["run"]), attempt=number(package["attempt"]))
    review = Review(target, Path.cwd())
    body = review.pr().get("body")
    require(isinstance(body, str), "Missing PR description")
    count = check_tests(review, jobs, str(body), args.test)
    check_screens(gh, package, args.screen)
    current, _ = load(gh, pr, target["head"], previous, expected_run=(target["run"], target["attempt"]))
    require(current == package and review.pr().get("body") == body, "Evidence or PR description changed; retry")
    print(f"PR #{pr} · {target['head']} · {text(obj(package['verification'])['url'])}")
    print(f"PASS: {len(jobs)} jobs, {len(records(package['artifacts']))} artifact records; "
          f"tier {package['risk_tier']} · {obj(package['issue'])['url']}")
    print(f"Named Python tests: {count or 'unchecked'} · PNG dimensions: {len(args.screen) or 'unchecked'}")
    print("Advisory only. Review remaining artifact contents, journeys and required decisions independently.")


def main() -> int:
    parser = argparse.ArgumentParser(prog="knowdom evidence", description=__doc__)
    parser.add_argument("action", choices=("collect", "validate"))
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--head", help="expected full PR head SHA")
    parser.add_argument("--previous-comment", type=int)
    parser.add_argument("--package", help="compare saved JSON against current GitHub evidence")
    parser.add_argument("--test", action="append", default=[], metavar="RUNNER:ID", help="require a named Python test")
    parser.add_argument("--screen", action="append", default=[], metavar="FLOW:PATH:WIDTHxHEIGHT",
                        help="require a PNG from a Playwright artifact")
    args = parser.parse_args()
    try:
        prepare(args)
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile,
            zlib.error, EOFError) as error:
        print(f"Evidence incomplete: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
