"""Scheduled, trusted publisher for the Independent review GitHub App check."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from tools.review_evidence import (
    Discovery,
    Evidence,
    InvalidEvidence,
    Pull,
    ReviewRequest,
    listing,
    number,
    obj,
    require,
    text,
)

CHECK = "Independent review"
INVALIDATED = "Review evidence invalidated"
VERDICTS = {"APPROVE", "REQUEST_CHANGES", "NEEDS_HUMAN_REVIEW"}
PUBLISH_REPO = "nonvisual/knowdom"
GITHUB_ACTIONS_APP_ID = 15368


class ControllerError(RuntimeError):
    pass


def decode(raw: str) -> object:
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        fields = dict(pairs)
        if len(pairs) != len(fields):
            raise ControllerError("duplicate JSON field")
        return fields

    try:
        return json.loads(raw, object_pairs_hook=unique)
    except ValueError as exc:
        raise ControllerError("invalid subprocess JSON") from exc


def invoke(
    argv: list[str], env: dict[str, str], timeout: int, payload: object = None,
) -> object:
    with subprocess.Popen(
        argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        cwd="/", env=env, encoding="utf-8", start_new_session=True,
    ) as process:
        try:
            output, _ = process.communicate(
                json.dumps(payload) if payload is not None else None, timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise ControllerError("subprocess timed out") from exc
        if process.returncode:
            raise ControllerError("subprocess returned a nonzero exit status")
        return decode(output)


@dataclass(frozen=True)
class GitHub:
    executable: str
    repo: str
    token: str | None

    def api(self, path: str, method: str = "GET", data: object = None) -> object:
        env = {"PATH": os.defpath, "GH_PROMPT_DISABLED": "1"}
        if self.token is not None:
            env["GH_TOKEN"] = self.token
        elif method != "GET":
            raise ControllerError("writes disabled in dry-run")
        else:
            env["HOME"] = str(Path.home())
        argv = [
            self.executable, "api", "--hostname", "github.com", "--method", method,
            "--header", "Accept: application/vnd.github+json",
            "--header", "X-GitHub-Api-Version: 2022-11-28",
            f"repos/{self.repo}{path}",
        ]
        if data is not None:
            argv += ["--input", "-"]
        return invoke(argv, env, 30, data)


def parse_report(raw: object, request: ReviewRequest) -> tuple[str, str]:
    result = obj(raw)
    expected = dict(request)
    require(result.keys() == expected.keys() | {"verdict", "report"}, "unexpected reviewer fields")
    require(
        all(type(result[key]) is type(value) and result[key] == value for key, value in expected.items()),
        "reviewer result does not match the request",
    )
    verdict, report = text(result.get("verdict")), text(result.get("report")).strip()
    require(verdict in VERDICTS, "invalid reviewer verdict")
    require(bool(report) and len(report.encode("utf-8")) <= 60_000, "empty or oversized review report")
    return verdict, report


@dataclass(frozen=True)
class Publisher:
    gh: GitHub
    app_id: int
    reviewer: str

    def owns(self, pull: Pull, row: dict[str, object]) -> bool:
        app = row.get("app")
        return (
            row.get("name") == CHECK and row.get("head_sha") == pull.head
            and app is not None and number(obj(app).get("id")) == self.app_id
        )

    def key(self, evidence: Evidence) -> str:
        pull = evidence.pull
        bundle = json.dumps([pull.id, pull.branch, pull.base, sorted(evidence.jobs), sorted(evidence.artifacts)])
        digest = hashlib.sha256(bundle.encode()).hexdigest()
        return f"review-v2:{pull.number}:{pull.head}:{evidence.run}:{evidence.attempt}:{digest}"

    def checks(self, pull: Pull) -> list[dict[str, object]]:
        checks = listing(self.gh.api(
            f"/commits/{pull.head}/check-runs?check_name=Independent%20review&filter=all&per_page=100"
            f"&app_id={self.app_id}",
        ), "check_runs")
        scope = f"{pull.number}:{pull.head}:[1-9][0-9]*:[1-9][0-9]*"
        pattern = re.compile(f"(?:review-v1:{scope}|review-v2:{scope}:[a-f0-9]{{64}})")
        return [
            row for row in checks
            if self.owns(pull, row) and isinstance(key := row.get("external_id"), str) and pattern.fullmatch(key)
        ]

    def reconcile(self, discovery: Discovery, pull: Pull, evidence: Evidence | None) -> None:
        key = self.key(evidence) if evidence is not None else None
        checks = self.checks(pull)
        matching = [row for row in checks if row.get("external_id") == key]
        stale = [
            row for row in checks if row.get("conclusion") == "success"
            and (row.get("external_id") != key or len(matching) != 1)
        ]
        for row in stale:
            discovery.current_pull(pull)
            check_id = number(row.get("id"))
            updated = obj(self.gh.api(f"/check-runs/{check_id}", "PATCH", {
                "status": "completed", "conclusion": "failure",
                "output": {
                    "title": INVALIDATED,
                    "summary": "This approval no longer has current Verification evidence. A new review is required.",
                },
            }))
            require(
                self.owns(pull, updated) and updated.get("id") == check_id
                and updated.get("external_id") == row.get("external_id")
                and (updated.get("status"), updated.get("conclusion")) == ("completed", "failure")
                and obj(updated.get("output")).get("title") == INVALIDATED,
                "GitHub did not confirm review invalidation",
            )
        require(len(matching) <= 1, "duplicate trusted review reservations; operator action required")

    def revalidate(self, evidence: Evidence) -> None:
        discovery = Discovery(self.gh.api)
        require(discovery.snapshot(evidence.pull) == evidence, "Verification evidence changed")
        discovery.current_pull(evidence.pull)

    def publish(self, evidence: Evidence) -> str:
        self.revalidate(evidence)
        key = self.key(evidence)
        matches = [row for row in self.checks(evidence.pull) if row.get("external_id") == key]
        require(len(matches) <= 1, "duplicate trusted review reservations; operator action required")
        if matches:
            output = matches[0].get("output")
            if output is not None and obj(output).get("title") == INVALIDATED:
                return "review invalidated; rerun Verification for fresh evidence"
            return "already reserved (may need operator recovery if still in progress)"
        reservation = obj(self.gh.api("/check-runs", "POST", {
            "name": CHECK, "head_sha": evidence.pull.head, "external_id": key,
            "status": "in_progress",
        }))
        require(self.owns(evidence.pull, reservation) and reservation.get("external_id") == key
                and reservation.get("status") == "in_progress"
                and reservation.get("conclusion") is None, "wrong App identity or review reservation")
        check_id = number(reservation.get("id"))
        request = evidence.request()
        verdict, report = parse_report(invoke([self.reviewer], {"PATH": os.defpath}, 900, request), request)
        self.revalidate(evidence)
        comment = obj(self.gh.api(f"/issues/{evidence.pull.number}/comments", "POST", {
            "body": (
                f"**Independent review: {verdict}**\n\n"
                f"Reviewed head: `{evidence.pull.head}` · "
                f"[Verification attempt {evidence.attempt}](https://github.com/{self.gh.repo}/actions/"
                f"runs/{evidence.run}/attempts/{evidence.attempt})\n\n{report}"
            ),
        }))
        comment_id = number(comment.get("id"))
        self.revalidate(evidence)
        conclusion = "success" if verdict == "APPROVE" else "failure"
        check = obj(self.gh.api(f"/check-runs/{check_id}", "PATCH", {
            "status": "completed", "conclusion": conclusion,
            "details_url": f"https://github.com/{self.gh.repo}/pull/{evidence.pull.number}#issuecomment-{comment_id}",
            "output": {"title": verdict, "summary": f"Verification run {evidence.run}, attempt {evidence.attempt}."},
        }))
        require(self.owns(evidence.pull, check) and check.get("external_id") == key and check.get("id") == check_id
                and (check.get("status"), check.get("conclusion")) == ("completed", conclusion),
                "published check response did not match the trusted reservation")
        return verdict


def scan(gh: GitHub, publisher: Publisher | None) -> int:
    discovery = Discovery(gh.api)
    eligible: list[Evidence] = []
    failed = False
    for row in discovery.candidates():
        pr = number(row.get("number"))
        try:
            pull = discovery.pull(row)
        except InvalidEvidence as exc:
            print(f"PR #{pr}: not eligible: {exc}")
            continue
        evidence = None
        try:
            evidence = discovery.snapshot(pull)
        except InvalidEvidence as exc:
            print(f"PR #{pr}: not eligible: {exc}")
        except (ControllerError, OSError, UnicodeError) as exc:
            print(f"PR #{pr}: could not read evidence: {exc}", file=sys.stderr)
            failed = True
        if publisher is not None:
            try:
                publisher.reconcile(discovery, pull, evidence)
            except (InvalidEvidence, ControllerError, OSError, UnicodeError) as exc:
                print(f"PR #{pr}: could not reconcile review: {exc}", file=sys.stderr)
                failed = True
                continue
        if evidence is not None:
            eligible.append(evidence)
    for evidence in eligible:
        pr = evidence.pull.number
        print(f"PR #{pr}: {json.dumps(evidence.request())}", flush=True)
        if publisher is not None:
            print(f"PR #{pr}: {publisher.publish(evidence)}")
    return int(failed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="trusted GitHub owner/repository")
    parser.add_argument("--dry-run", action="store_true", help="discover with gh user login; never write")
    parser.add_argument("--app-id", type=int, help="pinned GitHub App ID (not installation ID)")
    parser.add_argument("--reviewer", type=Path, help="absolute path of the trusted executable")
    parser.add_argument("--lock-file", type=Path, help="absolute path of the publisher's scheduler lock")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", args.repo) or args.repo.split("/")[1] in {".", ".."}:
        parser.error("--repo must be a GitHub owner/repository pair")
    if not args.dry_run and args.repo != PUBLISH_REPO:
        parser.error(f"publishing is restricted to {PUBLISH_REPO}")
    if not args.dry_run and args.app_id == GITHUB_ACTIONS_APP_ID:
        parser.error("the GitHub Actions App cannot publish independent review")
    executable = shutil.which("gh")
    if not executable:
        parser.error("gh is required on the trusted PATH")
    if args.dry_run and any(value is not None for value in (args.app_id, args.reviewer, args.lock_file)):
        parser.error("--dry-run does not accept publisher configuration")
    if not args.dry_run and (
        not args.app_id or args.app_id < 1
        or args.reviewer is None or not args.reviewer.is_absolute()
        or not args.reviewer.is_file() or not os.access(args.reviewer, os.X_OK)
        or args.lock_file is None or not args.lock_file.is_absolute()
    ):
        parser.error("publishing requires --app-id, an absolute executable --reviewer and absolute --lock-file")
    token = os.environ.pop("GH_TOKEN", None) if not args.dry_run else None
    if not args.dry_run and not token:
        parser.error("publishing requires a short-lived GitHub App installation GH_TOKEN")
    gh = GitHub(os.path.abspath(executable), args.repo, token)
    try:
        if args.dry_run:
            return scan(gh, None)
        with args.lock_file.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print("Independent review scan already running")
                return 0
            return scan(gh, Publisher(gh, args.app_id, str(args.reviewer)))
    except (ControllerError, InvalidEvidence, OSError, UnicodeError) as exc:
        print(f"Independent review stopped: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
