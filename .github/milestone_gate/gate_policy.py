import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import cast

Record = dict[str, object]
ACTIONS_APP_ID = 15368
SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
PATH = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*(?:/[a-zA-Z0-9_-][a-zA-Z0-9_.-]*)*")
RESTRICTED = re.compile(
    r"auth|account|recover|credential|password|token|erasure|privacy|security|pin|pairing|tablet|"
    r"economy|grading|verif|audit|dependency|lockfile|config|setup|fixture|policy|reviewer|"
    r"package(?:-lock)?\.json|npm-shrinkwrap\.json"
)
RESTRICTED_ROUTES = {"backend/app/kid_routes.py", "backend/app/family_data_routes.py"}


class Blocked(Exception):
    pass


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise Blocked(reason)


def obj(value: object) -> Record:
    if not isinstance(value, dict):
        raise Blocked("Expected an evidence object")
    return cast(Record, value)


def rows(value: object) -> list[Record]:
    if not isinstance(value, list):
        raise Blocked("Expected an evidence list")
    return [obj(item) for item in cast(list[object], value)]


def text(value: object) -> str:
    if not isinstance(value, str):
        raise Blocked("Expected evidence text")
    return value


def natural(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise Blocked("Expected a nonnegative evidence integer")
    return value


def identifier(value: object) -> int:
    result = natural(value)
    require(result > 0, "Invalid evidence ID")
    return result


def sha(value: object) -> str:
    result = text(value)
    require(SHA.fullmatch(result) is not None, "Invalid commit SHA")
    return result


def instant(value: object) -> datetime:
    value = text(value)
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value) is not None,
            "Expected a UTC timestamp")
    return datetime.fromisoformat(value)


def strict_json(data: bytes | str) -> object:
    def unique_pairs(pairs: list[tuple[str, object]]) -> Record:
        result = dict(pairs)
        require(len(result) == len(pairs), "Duplicate JSON key")
        return result

    return json.loads(data, object_pairs_hook=unique_pairs)


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def issue_digest(title: object, body: object) -> str:
    snapshot = [text(title), None if body is None else text(body)]
    return hashlib.sha256(canonical(snapshot).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class FrozenIssue:
    number: int
    digest: str


@dataclass(frozen=True)
class Grant:
    key: str
    milestone_id: int
    expires_at: datetime
    review_app_id: int
    tiers: frozenset[int]
    issues: dict[int, FrozenIssue]


def load_grants(raw: object) -> dict[int, Grant]:
    manifest = obj(raw)
    require(set(manifest) == {"grants"}, "Unknown manifest format")
    lookup: dict[int, Grant] = {}
    keys: set[str] = set()
    for row in rows(manifest["grants"]):
        require(set(row) == {"grant", "milestone_id", "expires_at", "review_app_id",
                             "allowed_tiers", "issues"}, "Unknown grant format")
        key = text(row["grant"])
        require(re.fullmatch(r"[a-z0-9-]{1,80}", key) is not None and key not in keys,
                "Invalid or duplicate grant key")
        keys.add(key)
        raw_tiers = row["allowed_tiers"]
        if not isinstance(raw_tiers, list):
            raise Blocked("Expected an explicit tier allowlist")
        tiers = frozenset(identifier(tier) for tier in cast(list[object], raw_tiers))
        require(bool(tiers) and tiers <= {1, 2} and len(tiers) == len(raw_tiers),
                "Only distinct Tier 1 or Tier 2 permissions are supported")
        reviewer = identifier(row["review_app_id"])
        require(reviewer != ACTIONS_APP_ID, "The reviewer must be a separate GitHub App")
        issues: dict[int, FrozenIssue] = {}
        for issue in rows(row["issues"]):
            require(set(issue) == {"id", "number", "digest"}, "Unknown frozen issue format")
            issue_id = identifier(issue["id"])
            digest = text(issue["digest"])
            require(issue_id not in issues and issue_id not in lookup
                    and DIGEST.fullmatch(digest) is not None, "Invalid or overlapping frozen issue")
            issues[issue_id] = FrozenIssue(identifier(issue["number"]), digest)
        require(bool(issues), "A grant must specify frozen issues")
        grant = Grant(key, identifier(row["milestone_id"]), instant(row["expires_at"]),
                      reviewer, tiers, issues)
        lookup.update(dict.fromkeys(issues, grant))
    return lookup


def path_tier(path: str) -> int:
    require(PATH.fullmatch(path) is not None and path not in RESTRICTED_ROUTES
            and RESTRICTED.search(path.lower()) is None,
            "Restricted or ambiguous changed path requires a human")
    parts = path.split("/")
    if path.startswith("frontend/src/") and path.endswith((".ts", ".tsx", ".css", ".json")):
        if len(parts) >= 5 and parts[2] == "features":
            return 2 if parts[3] in {"mission", "exercise"} else 1
        if path.startswith("frontend/src/shared/i18n/"):
            return 1
        if parts[2] in {"shared", "api"} and len(parts) >= 4:
            return 2
    if re.fullmatch(r"backend/app/(?:[a-z0-9_]+_routes\.py|schemas/[a-z0-9_]+\.py)", path):
        return 2
    raise Blocked("Changed path is outside the mechanical allowlist")


def classify(files: list[Record], pr: Record) -> int:
    require(0 < len(files) < 300 and len(files) == natural(pr["changed_files"]),
            "Changed files are missing, ambiguous or truncated")
    totals = [0, 0]
    tier = 1
    test_updated = False
    seen: set[str] = set()
    for file in files:
        path, status = text(file["filename"]), text(file["status"])
        require(path not in seen and status in {"added", "modified", "removed", "renamed"},
                "Unsupported or duplicate file change")
        seen.add(path)
        tier = max(tier, path_tier(path))
        if status == "renamed":
            tier = max(tier, path_tier(text(file["previous_filename"])))
        else:
            require("previous_filename" not in file, "Ambiguous previous filename")
        additions, deletions = natural(file["additions"]), natural(file["deletions"])
        patch = file.get("patch")
        require(additions + deletions > 0 and isinstance(patch, str) and patch.startswith("@@ "),
                "Binary, mode-only or unclassifiable diff requires a human")
        totals[0] += additions
        totals[1] += deletions
        test_updated |= (status in {"added", "modified"} and additions > 0
                         and path.endswith((".test.ts", ".test.tsx")))
    require(totals == [natural(pr["additions"]), natural(pr["deletions"])],
            "Comparison and pull request diff counts differ")
    require(sum(totals) <= 800, "Tier 3 diff requires a human")
    if tier == 1:
        require(sum(totals) < 300 and test_updated,
                "Tier 1 requires fewer than 300 changed lines and added or updated tests")
    return tier
