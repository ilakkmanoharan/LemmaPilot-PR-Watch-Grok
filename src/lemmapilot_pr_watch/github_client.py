"""Rate-limited GitHub REST + GraphQL client."""

from __future__ import annotations

import logging
import os
import time
from typing import Any

import requests

from .privacy import PRIVATE_PLACEHOLDER, redact_text

log = logging.getLogger(__name__)

API = "https://api.github.com"
GRAPHQL = "https://api.github.com/graphql"


class GitHubClient:
    def __init__(
        self,
        token: str | None = None,
        *,
        respect_rate_limit: bool = True,
        pause_seconds: float = 2.0,
        session: requests.Session | None = None,
        redact_config: dict[str, Any] | None = None,
    ) -> None:
        self.token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        self.respect_rate_limit = respect_rate_limit
        self.pause_seconds = pause_seconds
        self.redact_config = redact_config or {}
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "LemmaPilot-PR-Watch/0.1",
            }
        )
        if self.token:
            self.session.headers["Authorization"] = f"Bearer {self.token}"

    def _safe_err(self, method: str, path: str, status: int, text: str) -> str:
        safe_path = redact_text(self.redact_config, path) if self.redact_config else path
        safe_text = redact_text(self.redact_config, text[:400]) if self.redact_config else text[:400]
        if PRIVATE_PLACEHOLDER in safe_path or "<private" in safe_path:
            return f"GitHub API {method} <redacted> -> {status}"
        return f"GitHub API {method} {safe_path} -> {status}: {safe_text}"

    def _wait_for_rate_limit(self, response: requests.Response) -> None:
        if not self.respect_rate_limit:
            return
        remaining = response.headers.get("X-RateLimit-Remaining")
        reset = response.headers.get("X-RateLimit-Reset")
        if remaining is not None and int(remaining) <= 5 and reset:
            sleep_for = max(0, int(reset) - int(time.time())) + 1
            log.warning("GitHub rate limit low (%s remaining); sleeping %ss", remaining, sleep_for)
            time.sleep(min(sleep_for, 120))
        elif response.status_code == 403 and "rate limit" in (response.text or "").lower():
            log.warning("Hit GitHub rate limit; sleeping %ss", self.pause_seconds * 10)
            time.sleep(self.pause_seconds * 10)

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: float = 60.0,
    ) -> Any:
        url = path if path.startswith("http") else f"{API}{path}"
        response = self.session.request(method, url, params=params, json=json_body, timeout=timeout)
        self._wait_for_rate_limit(response)
        if response.status_code == 404:
            return None
        if response.status_code >= 400:
            raise RuntimeError(self._safe_err(method, path, response.status_code, response.text))
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

    def graphql(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self.session.post(
            GRAPHQL,
            json={"query": query, "variables": variables or {}},
            timeout=60.0,
        )
        self._wait_for_rate_limit(response)
        if response.status_code >= 400:
            raise RuntimeError(self._safe_err("POST", "/graphql", response.status_code, response.text))
        data = response.json()
        if data.get("errors"):
            msg = redact_text(self.redact_config, str(data["errors"]))
            raise RuntimeError(f"GraphQL errors: {msg}")
        return data.get("data") or {}

    def paginate(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        per_page: int = 100,
        max_pages: int = 5,
    ) -> list[Any]:
        params = dict(params or {})
        params.setdefault("per_page", per_page)
        items: list[Any] = []
        page = 1
        while page <= max_pages:
            params["page"] = page
            batch = self.get(path, params=params)
            if not batch:
                break
            if not isinstance(batch, list):
                items.append(batch)
                break
            items.extend(batch)
            if len(batch) < per_page:
                break
            page += 1
            if self.respect_rate_limit and self.pause_seconds:
                time.sleep(self.pause_seconds * 0.05)
        return items

    def get_repo(self, owner: str, repo: str) -> dict[str, Any] | None:
        return self.get(f"/repos/{owner}/{repo}")

    def get_pull(self, owner: str, repo: str, number: int) -> dict[str, Any] | None:
        return self.get(f"/repos/{owner}/{repo}/pulls/{number}")

    def get_pull_files(self, owner: str, repo: str, number: int, *, max_pages: int = 3) -> list[str]:
        files = self.paginate(f"/repos/{owner}/{repo}/pulls/{number}/files", max_pages=max_pages)
        return [f.get("filename", "") for f in files if isinstance(f, dict)]

    def get_issue_comments(self, owner: str, repo: str, number: int, *, max_pages: int = 2) -> list[dict[str, Any]]:
        return self.paginate(f"/repos/{owner}/{repo}/issues/{number}/comments", max_pages=max_pages)

    def get_reviews(self, owner: str, repo: str, number: int) -> list[dict[str, Any]]:
        return self.paginate(f"/repos/{owner}/{repo}/pulls/{number}/reviews", max_pages=2)

    def get_combined_status(self, owner: str, repo: str, ref: str) -> dict[str, Any] | None:
        return self.get(f"/repos/{owner}/{repo}/commits/{ref}/status")

    def get_check_runs(self, owner: str, repo: str, ref: str) -> list[dict[str, Any]]:
        data = self.get(f"/repos/{owner}/{repo}/commits/{ref}/check-runs", params={"per_page": 100})
        if isinstance(data, dict):
            return list(data.get("check_runs") or [])
        return []

    def list_open_issues_by_title(self, owner: str, repo: str, title: str) -> list[dict[str, Any]]:
        q = f'repo:{owner}/{repo} is:issue is:open in:title "{title}"'
        raw = self.get("/search/issues", params={"q": q, "per_page": 10})
        if isinstance(raw, dict):
            return list(raw.get("items") or [])
        return []

    def create_issue(
        self,
        owner: str,
        repo: str,
        *,
        title: str,
        body: str,
        labels: list[str] | None = None,
    ) -> dict[str, Any] | None:
        payload: dict[str, Any] = {"title": title, "body": body}
        if labels:
            payload["labels"] = labels
        return self.request("POST", f"/repos/{owner}/{repo}/issues", json_body=payload)

    def update_issue(self, owner: str, repo: str, number: int, *, body: str | None = None) -> dict[str, Any] | None:
        payload: dict[str, Any] = {}
        if body is not None:
            payload["body"] = body
        return self.request("PATCH", f"/repos/{owner}/{repo}/issues/{number}", json_body=payload)

    def pull_node_id(self, owner: str, repo: str, number: int) -> str | None:
        data = self.graphql(
            """
            query($owner:String!, $name:String!, $number:Int!) {
              repository(owner:$owner, name:$name) {
                pullRequest(number:$number) { id isDraft }
              }
            }
            """,
            {"owner": owner, "name": repo, "number": number},
        )
        pr = ((data.get("repository") or {}).get("pullRequest") or {})
        return pr.get("id")

    def mark_pr_ready(self, owner: str, repo: str, number: int) -> dict[str, Any]:
        """Convert draft PR to ready-for-review via GraphQL; verify result."""
        node_id = self.pull_node_id(owner, repo, number)
        if not node_id:
            raise RuntimeError("Could not resolve pull request node id")
        data = self.graphql(
            """
            mutation($id:ID!) {
              markPullRequestReadyForReview(input:{pullRequestId:$id}) {
                pullRequest { number isDraft url }
              }
            }
            """,
            {"id": node_id},
        )
        pr = ((data.get("markPullRequestReadyForReview") or {}).get("pullRequest") or {})
        # Read back via REST for confirmation
        verified = self.get_pull(owner, repo, number) or {}
        is_draft = verified.get("draft")
        if is_draft is True or pr.get("isDraft") is True:
            raise RuntimeError("markPullRequestReadyForReview did not clear draft flag")
        return {"graphql": pr, "verified_draft": bool(is_draft), "number": number}

    def update_pr_branch(self, owner: str, repo: str, number: int) -> dict[str, Any] | None:
        """
        Update a PR head branch by merging the base into it (GitHub update-branch).
        Works for fork-head PRs when the token can write the head repository.
        """
        return self.request(
            "PUT",
            f"/repos/{owner}/{repo}/pulls/{number}/update-branch",
            json_body={},
        )

    def update_pr_branch_with_sha(
        self, owner: str, repo: str, number: int, expected_head_sha: str
    ) -> dict[str, Any] | None:
        return self.request(
            "PUT",
            f"/repos/{owner}/{repo}/pulls/{number}/update-branch",
            json_body={"expected_head_sha": expected_head_sha},
        )

    def merge_upstream_into_head(
        self,
        owner: str,
        repo: str,
        *,
        base: str,
        head: str,
        commit_message: str,
    ) -> dict[str, Any] | None:
        """Merge base into head with a merge commit on owner/repo (never force-push)."""
        return self.request(
            "POST",
            f"/repos/{owner}/{repo}/merges",
            json_body={
                "base": head,
                "head": base,
                "commit_message": commit_message,
            },
        )

    def create_pull(
        self,
        owner: str,
        repo: str,
        *,
        title: str,
        head: str,
        base: str,
        body: str = "",
        draft: bool = False,
    ) -> dict[str, Any] | None:
        return self.request(
            "POST",
            f"/repos/{owner}/{repo}/pulls",
            json_body={
                "title": title,
                "head": head,
                "base": base,
                "body": body,
                "draft": draft,
            },
        )

    def merge_pull(
        self,
        owner: str,
        repo: str,
        number: int,
        *,
        sha: str,
        merge_method: str = "merge",
    ) -> dict[str, Any] | None:
        return self.request(
            "PUT",
            f"/repos/{owner}/{repo}/pulls/{number}/merge",
            json_body={"sha": sha, "merge_method": merge_method},
        )

    def get_contents(
        self, owner: str, repo: str, path: str, *, ref: str = "main"
    ) -> Any:
        return self.get(f"/repos/{owner}/{repo}/contents/{path}", params={"ref": ref})

    def get_file_text(
        self, owner: str, repo: str, path: str, *, ref: str = "main"
    ) -> str | None:
        data = self.get_contents(owner, repo, path, ref=ref)
        if not isinstance(data, dict) or data.get("type") == "dir":
            return None
        encoding = data.get("encoding")
        content = data.get("content")
        if encoding == "base64" and isinstance(content, str):
            import base64

            raw = base64.b64decode(content)
            return raw.decode("utf-8", errors="replace")
        if isinstance(content, str) and content:
            return content
        download = data.get("download_url")
        if download:
            resp = self.session.get(download, timeout=60.0)
            if resp.status_code == 200:
                return resp.text
        return None

    def get_tree(
        self,
        owner: str,
        repo: str,
        tree_sha: str,
        *,
        recursive: bool = True,
    ) -> dict[str, Any] | None:
        params = {"recursive": "1"} if recursive else None
        return self.get(f"/repos/{owner}/{repo}/git/trees/{tree_sha}", params=params)

    def list_branches(
        self, owner: str, repo: str, *, max_pages: int = 2
    ) -> list[dict[str, Any]]:
        return [
            b
            for b in self.paginate(f"/repos/{owner}/{repo}/branches", max_pages=max_pages)
            if isinstance(b, dict)
        ]

    def path_occupied_on_default(
        self, owner: str, repo: str, path: str, *, ref: str = "main"
    ) -> bool:
        data = self.get_contents(owner, repo, path, ref=ref)
        return data is not None

    def search_code(self, query: str, *, max_pages: int = 1) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            raw = self.get("/search/code", params={"q": query, "per_page": 50, "page": page})
            if not isinstance(raw, dict):
                break
            batch = raw.get("items") or []
            items.extend(batch)
            if len(batch) < 50:
                break
        return items
