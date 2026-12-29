"""Rate-limited GitHub REST client (read-heavy; writes gated elsewhere)."""

from __future__ import annotations

import logging
import os
import time
from typing import Any

import requests

log = logging.getLogger(__name__)

API = "https://api.github.com"


class GitHubClient:
    def __init__(
        self,
        token: str | None = None,
        *,
        respect_rate_limit: bool = True,
        pause_seconds: float = 2.0,
        session: requests.Session | None = None,
    ) -> None:
        self.token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        self.respect_rate_limit = respect_rate_limit
        self.pause_seconds = pause_seconds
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
            raise RuntimeError(f"GitHub API {method} {path} -> {response.status_code}: {response.text[:400]}")
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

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

    def search_issues(self, query: str, *, max_pages: int = 3) -> list[dict[str, Any]]:
        return self.paginate(
            "/search/issues",
            params={"q": query, "sort": "updated", "order": "desc"},
            per_page=100,
            max_pages=max_pages,
        )

    def list_pulls(
        self,
        owner: str,
        repo: str,
        *,
        state: str = "open",
        author: str | None = None,
        max_pages: int = 5,
    ) -> list[dict[str, Any]]:
        # Prefer search when filtering by author (list pulls has no author filter).
        if author:
            q = f"repo:{owner}/{repo} is:pr state:{state} author:{author}"
            results = self.search_issues(q, max_pages=max_pages)
            # search/issues wraps in {"items": [...]} when not paginated via our helper wrongly —
            # our paginate expects a list; for /search/issues the body is an object.
            # Handle both shapes.
            if results and isinstance(results[0], dict) and "items" in results[0] and "total_count" in results[0]:
                items: list[dict[str, Any]] = []
                for page_obj in results:
                    items.extend(page_obj.get("items") or [])
                return items
            # When API returns {"total_count", "items"} once:
            if isinstance(results, list) and results and "pull_request" in (results[0] or {}):
                return results  # type: ignore[return-value]
            return results  # type: ignore[return-value]

        return self.paginate(f"/repos/{owner}/{repo}/pulls", params={"state": state}, max_pages=max_pages)

    def get_pull(self, owner: str, repo: str, number: int) -> dict[str, Any] | None:
        return self.get(f"/repos/{owner}/{repo}/pulls/{number}")

    def get_pull_files(self, owner: str, repo: str, number: int, *, max_pages: int = 3) -> list[str]:
        files = self.paginate(
            f"/repos/{owner}/{repo}/pulls/{number}/files",
            max_pages=max_pages,
        )
        return [f.get("filename", "") for f in files if isinstance(f, dict)]

    def get_issue_comments(self, owner: str, repo: str, number: int, *, max_pages: int = 2) -> list[dict[str, Any]]:
        return self.paginate(
            f"/repos/{owner}/{repo}/issues/{number}/comments",
            max_pages=max_pages,
        )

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
        # Handle search envelope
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

    def mark_pr_ready(self, owner: str, repo: str, number: int) -> dict[str, Any] | None:
        """Convert draft PR to ready-for-review (requires write token with pull_requests)."""
        # GraphQL is the reliable path; REST also accepts draft=false on some orgs.
        return self.request(
            "PATCH",
            f"/repos/{owner}/{repo}/pulls/{number}",
            json_body={"draft": False},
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
        """Merge base into head with a merge commit (never force-push)."""
        return self.request(
            "POST",
            f"/repos/{owner}/{repo}/merges",
            json_body={
                "base": head,
                "head": base,
                "commit_message": commit_message,
            },
        )
