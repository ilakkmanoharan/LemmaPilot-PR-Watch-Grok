"""Safe write actions — off by default, dry-run unless explicitly enabled."""

from __future__ import annotations

import logging
import os
import re
from typing import Any

from .config import cross_repo_token, redact_repo
from .github_client import GitHubClient
from .guardrails import check_action
from .privacy import public_safe_structure

log = logging.getLogger(__name__)

BATCH_TITLE = re.compile(r"^\s*\[batch\]", re.I)


def is_batch_pr(pr: dict[str, Any]) -> bool:
    title = pr.get("title") or ""
    return bool(BATCH_TITLE.match(title))


def mark_draft_ready(
    client: GitHubClient,
    config: dict[str, Any],
    repo: str,
    number: int,
) -> dict[str, Any]:
    """Mark a ready draft PR as non-draft via GraphQL; verify."""
    public = redact_repo(config, repo)
    gate = check_action("mark_draft_ready", config, repo=repo, number=number)
    if not gate.allowed:
        return {
            "ok": False,
            "dry_run": True,
            "reason": gate.reason,
            "repo": public,
            "number": number,
        }
    owner, _, name = repo.partition("/")
    result = client.mark_pr_ready(owner, name, number)
    return {
        "ok": True,
        "dry_run": False,
        "verified": result.get("verified_draft") is False,
        "result": result,
        "repo": public,
        "number": number,
    }


def refresh_stale_branch(
    client: GitHubClient,
    config: dict[str, Any],
    repo: str,
    *,
    number: int,
    pr: dict[str, Any] | None = None,
    refreshed_heads: set[str] | None = None,
) -> dict[str, Any]:
    """Read and validate the live owner-controlled fork head; never write upstream.

    The deployment interlock blocks execution. If an independently authorized
    future worker enables this function, only GitHub's PR-specific update-branch
    endpoint with expected_head_sha is allowed (no ambiguous /merges fallback).
    """
    public = redact_repo(config, repo)
    pr = pr or {}
    if is_batch_pr(pr):
        return {"ok": False, "skipped": True, "reason": "Waiting batch; no refresh."}
    gate = check_action("refresh_stale_branch", config, repo=repo, number=number)
    if not gate.allowed:
        return {"ok": False, "dry_run": True, "reason": gate.reason}
    owner, _, name = repo.partition("/")
    authorized = config.get("owner_login") or "ilakkmanoharan"
    live = client.get_pull(owner, name, number) or {}
    head = live.get("head") or {}
    head_repo = head.get("repo") or {}
    base_repo = ((live.get("base") or {}).get("repo") or {}).get("full_name")
    sha, ref = head.get("sha"), head.get("ref")
    if (live.get("state") != "open" or (live.get("user") or {}).get("login") != authorized
            or base_repo != repo or is_batch_pr(live)
            or live.get("mergeable_state") not in {"behind", "dirty"}
            or (head_repo.get("owner") or {}).get("login") != authorized
            or not head_repo.get("full_name", "").startswith(authorized + "/")
            or head_repo.get("full_name") != pr.get("head_repo")
            or not sha or not re.fullmatch(r"[0-9a-f]{40}", sha)
            or sha != pr.get("head_sha") or not ref or ref != pr.get("head_ref")):
        return {"ok": False, "skipped": True, "reason": "Current owner-controlled head, base, SHA or stale status not established."}
    key = f"{head_repo['full_name']}:{ref}:{sha}"
    if refreshed_heads is not None and key in refreshed_heads:
        return {"ok": False, "skipped": True, "reason": "Head already attempted."}
    if refreshed_heads is not None:
        refreshed_heads.add(key)  # reserve before any write; no ambiguous retry
    try:
        client.update_pr_branch_with_sha(owner, name, number, sha)
        result = client.get_pull(owner, name, number) or {}
    except Exception:
        return {"ok": False, "reason": "Update-branch failed or uncertain; reconcile same PR, no fallback."}
    updated = result.get("head") or {}
    delivered = ((updated.get("repo") or {}).get("full_name") == head_repo["full_name"]
                 and updated.get("ref") == ref and bool(updated.get("sha")) and updated.get("sha") != sha)
    return {"ok": delivered, "dry_run": False, "reason": "New head observed." if delivered else "Update queued or unverified; no retry."}


def target_occupied(client: GitHubClient, upstream_repo: str, target_path: str) -> bool:
    owner, _, name = upstream_repo.partition("/")
    if client.path_occupied_on_default(owner, name, target_path):
        return True
    # Open PRs touching the path
    q = f"repo:{upstream_repo} is:pr is:open {target_path}"
    raw = client.get("/search/issues", params={"q": q, "per_page": 5})
    if isinstance(raw, dict) and (raw.get("total_count") or 0) > 0:
        return True
    return False


def open_prepared_submission(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    upstream_repo: str,
    target: str,
    head: str,
    title: str,
    body: str = "",
    base: str = "main",
) -> dict[str, Any]:
    """No independent submission mechanism: the canonical worker owns oma.sh."""
    return {"ok": False, "dry_run": True, "implemented": False,
            "reason": "Official delivery reserved for the canonical hourly worker."}


def apply_safe_actions_for_findings(
    client: GitHubClient,
    config: dict[str, Any],
    findings: list[dict[str, Any]],
    prs_by_key: dict[tuple[str, int], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Attempt configured safe actions for matching findings (still gated)."""
    results: list[dict[str, Any]] = []
    refreshed_heads: set[str] = set()
    for f in findings:
        if f.get("protected"):
            results.append({"skipped": True, "reason": "protected", "finding": f.get("kind")})
            continue
        kind = f.get("kind")
        repo = f.get("repo") or ""
        number = int(f.get("number") or 0)
        pr = prs_by_key.get((repo, number)) or {}
        if kind == "draft_ready":
            results.append(mark_draft_ready(client, config, repo, number))
        elif kind == "stale_or_conflict":
            # Only refresh when behind/dirty — never on bare CI failure.
            results.append(
                refresh_stale_branch(
                    client,
                    config,
                    repo,
                    number=number,
                    pr=pr,
                    refreshed_heads=refreshed_heads,
                )
            )
        elif kind == "ci_failing":
            results.append(
                {
                    "skipped": True,
                    "reason": "CI failure alone does not trigger branch refresh.",
                    "repo": redact_repo(config, repo),
                    "number": number,
                }
            )
    return public_safe_structure(config, results)


def process_prepared_submissions(client, config, *, children=None, parent_alerts=None):
    """No second writer. Private intent and proof delivery belong to the canonical worker."""
    return []
