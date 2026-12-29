"""Safe write actions — off by default, dry-run unless explicitly enabled."""

from __future__ import annotations

import logging
from typing import Any

from .github_client import GitHubClient
from .guardrails import check_action

log = logging.getLogger(__name__)


def mark_draft_ready(
    client: GitHubClient,
    config: dict[str, Any],
    repo: str,
    number: int,
) -> dict[str, Any]:
    """Mark a ready draft PR as non-draft."""
    gate = check_action("mark_draft_ready", config, repo=repo, number=number)
    if not gate.allowed:
        return {"ok": False, "dry_run": True, "reason": gate.reason, "repo": repo, "number": number}
    owner, _, name = repo.partition("/")
    result = client.mark_pr_ready(owner, name, number)
    return {"ok": True, "dry_run": False, "result": result, "repo": repo, "number": number}


def refresh_stale_branch(
    client: GitHubClient,
    config: dict[str, Any],
    repo: str,
    *,
    head_ref: str,
    base_ref: str = "main",
) -> dict[str, Any]:
    """
    Refresh a stale branch by merging upstream main with a merge commit.
    Never force-pushes.
    """
    gate = check_action("refresh_stale_branch", config, repo=repo, number=0, force=False)
    # number=0 won't match protected list; still block force.
    if not gate.allowed:
        return {
            "ok": False,
            "dry_run": True,
            "reason": gate.reason,
            "repo": repo,
            "head_ref": head_ref,
            "base_ref": base_ref,
        }
    owner, _, name = repo.partition("/")
    msg = f"Merge {base_ref} into {head_ref} (LemmaPilot PR-Watch; merge commit only)"
    result = client.merge_upstream_into_head(
        owner,
        name,
        base=base_ref,
        head=head_ref,
        commit_message=msg,
    )
    return {
        "ok": True,
        "dry_run": False,
        "result": result,
        "repo": repo,
        "head_ref": head_ref,
        "base_ref": base_ref,
    }


def open_prepared_submission(
    config: dict[str, Any],
    *,
    target: str,
    prepared_branch: str,
    occupied: bool = False,
) -> dict[str, Any]:
    """
    Open a prepared, pre-approved upstream submission.
    Actual `oma.sh` / site delivery is operator-provided; this records intent
    and refuses occupied targets. Requires CROSS_REPO_TOKEN (documented in SETUP).
    """
    gate = check_action(
        "open_prepared_submission",
        config,
        duplicates_target=occupied,
    )
    if occupied:
        return {
            "ok": False,
            "reason": "Target occupied; never duplicate an occupied target.",
            "target": target,
        }
    if not gate.allowed:
        return {
            "ok": False,
            "dry_run": True,
            "reason": gate.reason,
            "target": target,
            "prepared_branch": prepared_branch,
        }
    # Cross-repo writes need CROSS_REPO_TOKEN; default GITHUB_TOKEN cannot write upstream.
    import os

    if not os.environ.get("CROSS_REPO_TOKEN"):
        return {
            "ok": False,
            "reason": (
                "CROSS_REPO_TOKEN secret required to write to other repositories. "
                "Default GITHUB_TOKEN cannot open upstream PRs."
            ),
            "target": target,
        }
    return {
        "ok": True,
        "dry_run": False,
        "target": target,
        "prepared_branch": prepared_branch,
        "note": "Invocation hook only — operator wires oma.sh / gh pr create with CROSS_REPO_TOKEN.",
    }


def apply_safe_actions_for_findings(
    client: GitHubClient,
    config: dict[str, Any],
    findings: list[dict[str, Any]],
    prs_by_key: dict[tuple[str, int], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Attempt configured safe actions for matching findings (still gated)."""
    results: list[dict[str, Any]] = []
    for f in findings:
        if f.get("protected"):
            results.append({"skipped": True, "reason": "protected", "finding": f.get("kind")})
            continue
        kind = f.get("kind")
        repo = f.get("repo") or ""
        number = int(f.get("number") or 0)
        if kind == "draft_ready":
            results.append(mark_draft_ready(client, config, repo, number))
        elif kind in {"stale_or_conflict", "ci_failing"}:
            pr = prs_by_key.get((repo, number)) or {}
            head = pr.get("head_ref")
            base = pr.get("base_ref") or "main"
            if head:
                results.append(
                    refresh_stale_branch(client, config, repo, head_ref=head, base_ref=base)
                )
    return results
