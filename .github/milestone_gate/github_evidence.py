import http.client
import json
import re
from typing import Protocol
from urllib.parse import urlencode

from gate_policy import Blocked, Record, natural, obj, require, rows, strict_json

MAX_RESPONSE_BYTES = 4 * 1024 * 1024
PAGE_SIZE = 100
MAX_PAGES = 10


class API(Protocol):
    def get(self, path: str) -> object: ...

    def closing_issues(self, pr_number: int) -> Record: ...


class GitHub:
    def __init__(self, repository: str, token: str):
        require(re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", repository) is not None
                and bool(token), "Missing GitHub identity or authorization")
        self.owner, self.repo = repository.split("/")
        self.root = f"/repos/{repository}"
        self.token = token

    def request(self, method: str, path: str, body: str | None = None) -> object:
        connection = http.client.HTTPSConnection("api.github.com", timeout=15)
        try:
            connection.request(method, path, body=body, headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "knowdom-milestone-eligibility",
                "X-GitHub-Api-Version": "2022-11-28",
            })
            response = connection.getresponse()
            require(response.status == 200, "GitHub API did not return usable evidence")
            data = response.read(MAX_RESPONSE_BYTES + 1)
            require(len(data) <= MAX_RESPONSE_BYTES, "GitHub API evidence exceeds the read limit")
            return strict_json(data)
        except (OSError, http.client.HTTPException) as exc:
            raise Blocked("Could not read live GitHub evidence") from exc
        finally:
            connection.close()

    def get(self, path: str) -> object:
        return self.request("GET", self.root + path)

    def closing_issues(self, pr_number: int) -> Record:
        query = """
          query($owner: String!, $repo: String!, $number: Int!) {
            repository(owner: $owner, name: $repo) {
              pullRequest(number: $number) {
                headRefOid baseRefOid
                closingIssuesReferences(first: 2) {
                  totalCount pageInfo { hasNextPage }
                  nodes { fullDatabaseId number createdAt lastEditedAt repository { nameWithOwner } }
                }
              }
            }
          }
        """
        body = json.dumps({"query": query, "variables": {
            "owner": self.owner, "repo": self.repo, "number": pr_number,
        }})
        result = obj(self.request("POST", "/graphql", body))
        require("errors" not in result, "Closing issue evidence was incomplete")
        return obj(obj(obj(result["data"])["repository"])["pullRequest"])


def all_pages(api: API, path: str, key: str | None = None, **query: str) -> list[Record]:
    result: list[Record] = []
    expected: int | None = None
    for page in range(1, MAX_PAGES + 1):
        value = api.get(f"{path}?{urlencode(dict(query, per_page=PAGE_SIZE, page=page))}")
        if key is not None:
            data = obj(value)
            count = natural(data["total_count"])
            require(count < PAGE_SIZE * MAX_PAGES and (expected is None or count == expected),
                    "GitHub evidence listing is too large or changed during pagination")
            expected = count
            batch = rows(data[key])
        else:
            batch = rows(value)
        require(len(batch) <= PAGE_SIZE, "Unexpected GitHub evidence page size")
        result.extend(batch)
        if len(batch) < PAGE_SIZE:
            require(expected is None or len(result) == expected, "Incomplete GitHub evidence listing")
            return result
    raise Blocked("GitHub evidence pagination limit reached")
