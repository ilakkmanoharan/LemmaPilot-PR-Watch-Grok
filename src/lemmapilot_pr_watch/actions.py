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

    head_ok, head_reason = prepared_file_on_head(client, config, head=head, target=target)
    if not head_ok:
        return {
            "ok": False,
            "implemented": True,
            "reason": head_reason,
            "target": target,
            "upstream": public_up,
            "head": head,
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


def parse_head_ref(head: str, config: dict[str, Any]) -> tuple[str, str, str]:
    """Return (owner, repo, branch) for a prepared head `owner:branch` or `branch`."""
    owner_login = config.get("owner_login") or "ilakkmanoharan"
    if ":" in head:
        left, _, branch = head.partition(":")
        if "/" in left:
            repo_owner, _, repo_name = left.partition("/")
            return repo_owner, repo_name, branch
        return left, "open-math-agents", branch
    return owner_login, "open-math-agents", head


def prepared_file_on_head(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    head: str,
    target: str,
) -> tuple[bool, str]:
    """Require the prepared file to exist on the head branch at the target path."""
    owner, repo, branch = parse_head_ref(head, config)
    if not branch or not target:
        return False, "Prepared submission needs a head branch and target path."
    data = client.get_contents(owner, repo, target, ref=branch)
    if data is None:
        return False, (
            f"Prepared file `{target}` is missing on head `{owner}/{repo}:{branch}`."
        )
    if isinstance(data, dict) and data.get("type") == "dir":
        return False, f"Head path `{target}` is a directory, not the prepared file."
    return True, "ok"


def _child_is_free_for_target(
    children: list[dict[str, Any]],
    target: str,
) -> tuple[bool, dict[str, Any] | None]:
    stem = Path_stem_from_target(target)
    for child in children:
        node = child.get("child_node") or ""
        paths = child.get("candidate_paths") or []
        if target in paths or (node and (stem == node or stem.startswith(node + "."))):
            free = child.get("status") in {"free_prepared", "free_unprepared"}
            return free, child
    # No scanned child matched: treat unknown occupancy as not free.
    return False, None


def Path_stem_from_target(target: str) -> str:
    name = target.rsplit("/", 1)[-1]
    return name[:-5] if name.endswith(".lean") else name


def process_prepared_submissions(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    children: list[dict[str, Any]] | None = None,
    parent_alerts: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """
    Open or dry-run report each pre-approved prepared submission.
    Requires parent merged (when parent_pr is set) and the child target free.
    """
    from .watcher import parent_is_merged

    results: list[dict[str, Any]] = []
    entries = list(config.get("prepared_submissions") or [])
    children = children or []
    parent_alerts = parent_alerts or []
    if not entries:
        return results

    for entry in entries:
        upstream = entry.get("upstream") or entry.get("upstream_repo") or ""
        target = entry.get("target") or ""
        head = entry.get("head") or ""
        title = entry.get("title") or f"[batch] {Path_stem_from_target(target)}"
        body = entry.get("body") or ""
        parent_pr = entry.get("parent_pr") or ""
        public_up = redact_repo(config, upstream)
        row: dict[str, Any] = {
            "upstream": public_up,
            "target": target,
            "head": head,
            "title": title,
            "parent_pr": parent_pr,
        }

        if parent_pr and not parent_is_merged(client, parent_pr):
            row.update({"ok": False, "skipped": True, "reason": "Parent is not merged."})
            results.append(row)
            continue

        free, child = _child_is_free_for_target(children, target)
        if children and not free:
            status = (child or {}).get("status") or "unknown"
            row.update(
                {
                    "ok": False,
                    "skipped": True,
                    "reason": f"Child is not free (status={status}).",
                    "child_status": status,
                }
            )
            results.append(row)
            continue
        if not children:
            # Fall back to occupancy check only; still require an alert or parent merge.
            if parent_pr:
                pass
            elif not any(
                (a.get("child_target") or "") in target or target.endswith((a.get("child_target") or "") + ".lean")
                for a in parent_alerts
            ):
                row.update(
                    {
                        "ok": False,
                        "skipped": True,
                        "reason": "No free-child parent-watch match for this target.",
                    }
                )
                results.append(row)
                continue

        head_ok, head_reason = prepared_file_on_head(client, config, head=head, target=target)
        if not head_ok:
            row.update({"ok": False, "reason": head_reason})
            results.append(row)
            continue

        gate = check_action("open_prepared_submission", config)
        if not gate.allowed:
            row.update(
                {
                    "ok": False,
                    "dry_run": True,
                    "would_submit": True,
                    "reason": gate.reason,
                    "report": (
                        f"Would submit `{target}` from `{head}` to `{public_up}` "
                        f"titled {title!r}."
                    ),
                }
            )
            results.append(row)
            continue

        opened = open_prepared_submission(
            client,
            config,
            upstream_repo=upstream,
            target=target,
            head=head,
            title=title,
            body=body,
        )
        results.append({**row, **opened})
    return public_safe_structure(config, results)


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
