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
    """
    Refresh a stale PR head by merging base into it.

    Uses the PR update-branch endpoint so fork-head upstream PRs update the fork
    branch. Never force-pushes. Skips [batch] PRs. One refresh per head per run.
    """
    public = redact_repo(config, repo)
    pr = pr or {}
    head_ref = pr.get("head_ref") or ""
    head_sha = pr.get("head_sha") or ""
    head_key = f"{repo}:{head_ref or head_sha or number}"

    gate = check_action("refresh_stale_branch", config, repo=repo, number=number)
    if not gate.allowed:
        return {
            "ok": False,
            "dry_run": True,
            "reason": gate.reason,
            "repo": public,
            "number": number,
            "head_ref": head_ref,
        }

    if is_batch_pr(pr):
        return {
            "ok": False,
            "skipped": True,
            "reason": "Do not push fixes to a waiting [batch] PR (Left to Solve rule).",
            "repo": public,
            "number": number,
        }

    if refreshed_heads is not None and head_key in refreshed_heads:
        return {
            "ok": False,
            "skipped": True,
            "reason": "Already refreshed this head once in this run.",
            "repo": public,
            "number": number,
            "head_ref": head_ref,
        }

    owner, _, name = repo.partition("/")
    try:
        if head_sha:
            result = client.update_pr_branch_with_sha(owner, name, number, head_sha)
        else:
            result = client.update_pr_branch(owner, name, number)
    except RuntimeError as exc:
        # Fallback: merge upstream default into the head repo/branch when we can.
        head = pr.get("head") if isinstance(pr.get("head"), dict) else {}
        head_repo = (head.get("repo") or {}).get("full_name") if isinstance(head, dict) else None
        # Ledger shape may store head_owner/head_repo
        head_repo = head_repo or pr.get("head_repo")
        base_ref = pr.get("base_ref") or "main"
        if head_repo and head_ref:
            h_owner, _, h_name = head_repo.partition("/")
            msg = f"Merge {base_ref} into {head_ref} (LemmaPilot PR-Watch; merge commit only)"
            # Merge the upstream base ref into the fork head branch.
            # Caller should pass a client that can write the fork.
            try:
                # Fetch upstream default SHA via the PR base repo
                result = client.merge_upstream_into_head(
                    h_owner,
                    h_name,
                    base=f"{owner}:{base_ref}",
                    head=head_ref,
                    commit_message=msg,
                )
            except RuntimeError as exc2:
                return {
                    "ok": False,
                    "reason": f"update-branch failed; fork merge also failed: {exc2}",
                    "update_branch_error": str(exc),
                    "repo": public,
                    "number": number,
                }
        else:
            return {
                "ok": False,
                "reason": f"update-branch failed: {exc}",
                "repo": public,
                "number": number,
            }

    if refreshed_heads is not None:
        refreshed_heads.add(head_key)

    # Read back mergeable state
    verified = client.get_pull(owner, name, number) or {}
    return {
        "ok": True,
        "dry_run": False,
        "result": result,
        "repo": public,
        "number": number,
        "head_ref": head_ref,
        "verified_mergeable_state": verified.get("mergeable_state"),
        "verified_head_sha": (verified.get("head") or {}).get("sha"),
    }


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
    """
    Open a prepared, pre-approved upstream submission from a fork head.

    Requires CROSS_REPO_TOKEN (or LEMMAPILOT_CROSS_REPO_TOKEN). Checks occupancy
    first. Verifies the created PR by reading it back. Never reports ok for a no-op.
    """
    public_up = redact_repo(config, upstream_repo)
    gate = check_action("open_prepared_submission", config)
    if not gate.allowed:
        return {
            "ok": False,
            "dry_run": True,
            "implemented": True,
            "reason": gate.reason,
            "target": target,
            "upstream": public_up,
        }

    token = cross_repo_token()
    if not token:
        return {
            "ok": False,
            "implemented": True,
            "reason": (
                "CROSS_REPO_TOKEN secret required to open upstream PRs. "
                "Default GITHUB_TOKEN cannot write to other repositories. "
                "Workflows must export secrets.CROSS_REPO_TOKEN as env CROSS_REPO_TOKEN "
                "(not only remap it onto GITHUB_TOKEN)."
            ),
            "target": target,
            "upstream": public_up,
        }

    if target_occupied(client, upstream_repo, target):
        return {
            "ok": False,
            "implemented": True,
            "reason": "Target occupied; never duplicate an occupied target.",
            "target": target,
            "upstream": public_up,
        }

    owner, _, name = upstream_repo.partition("/")
    created = client.create_pull(
        owner,
        name,
        title=title,
        head=head,
        base=base,
        body=body or f"Prepared submission for `{target}` (LemmaPilot PR-Watch).",
        draft=False,
    )
    if not created or not created.get("number"):
        return {
            "ok": False,
            "implemented": True,
            "reason": "create_pull returned no PR number",
            "target": target,
            "upstream": public_up,
        }

    number = int(created["number"])
    verified = client.get_pull(owner, name, number)
    if not verified:
        return {
            "ok": False,
            "implemented": True,
            "reason": "PR create appeared to succeed but read-back failed",
            "number": number,
            "target": target,
            "upstream": public_up,
        }
    return {
        "ok": True,
        "dry_run": False,
        "implemented": True,
        "verified": True,
        "number": number,
        "url": verified.get("html_url"),
        "target": target,
        "upstream": public_up,
        "head": head,
    }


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
