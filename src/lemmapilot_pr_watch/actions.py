"""Safe write actions — off by default, dry-run unless explicitly enabled."""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

from .config import cross_repo_token, redact_repo
from .github_client import GitHubClient
from .guardrails import check_action
from .privacy import public_safe_structure

log = logging.getLogger(__name__)

BATCH_TITLE = re.compile(r"^\s*\[batch\]", re.I)
CHILD_PATH = re.compile(
    r"^(?:proofs|reductions)/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.lean$"
)
SHA256 = re.compile(r"^[0-9a-f]{64}$")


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
    """Validate the live owner-controlled fork head; update-branch only (no /merges)."""
    public = redact_repo(config, repo)
    pr = pr or {}
    if is_batch_pr(pr):
        return {"ok": False, "skipped": True, "reason": "Waiting batch; no refresh.", "repo": public, "number": number}
    gate = check_action("refresh_stale_branch", config, repo=repo, number=number)
    if not gate.allowed:
        return {"ok": False, "dry_run": True, "reason": gate.reason, "repo": public, "number": number}
    owner, _, name = repo.partition("/")
    authorized = config.get("owner_login") or "ilakkmanoharan"
    live = client.get_pull(owner, name, number) or {}
    head = live.get("head") or {}
    head_repo = head.get("repo") or {}
    base_repo = ((live.get("base") or {}).get("repo") or {}).get("full_name")
    sha, ref = head.get("sha"), head.get("ref")
    if (
        live.get("state") != "open"
        or (live.get("user") or {}).get("login") != authorized
        or base_repo != repo
        or is_batch_pr(live)
        or live.get("mergeable_state") not in {"behind", "dirty"}
        or (head_repo.get("owner") or {}).get("login") != authorized
        or not head_repo.get("full_name", "").startswith(authorized + "/")
        or head_repo.get("full_name") != pr.get("head_repo")
        or not sha
        or not re.fullmatch(r"[0-9a-f]{40}", sha)
        or sha != pr.get("head_sha")
        or not ref
        or ref != pr.get("head_ref")
    ):
        return {
            "ok": False,
            "skipped": True,
            "reason": "Current owner-controlled head, base, SHA or stale status not established.",
            "repo": public,
            "number": number,
        }
    key = f"{head_repo['full_name']}:{ref}:{sha}"
    if refreshed_heads is not None and key in refreshed_heads:
        return {"ok": False, "skipped": True, "reason": "Head already attempted.", "repo": public, "number": number}
    if refreshed_heads is not None:
        refreshed_heads.add(key)
    try:
        client.update_pr_branch_with_sha(owner, name, number, sha)
        result = client.get_pull(owner, name, number) or {}
    except Exception:
        return {
            "ok": False,
            "reason": "Update-branch failed or uncertain; reconcile same PR, no fallback.",
            "repo": public,
            "number": number,
        }
    updated = result.get("head") or {}
    delivered = (
        ((updated.get("repo") or {}).get("full_name") == head_repo["full_name"])
        and updated.get("ref") == ref
        and bool(updated.get("sha"))
        and updated.get("sha") != sha
    )
    return {
        "ok": delivered,
        "dry_run": False,
        "reason": "New head observed." if delivered else "Update queued or unverified; no retry.",
        "repo": public,
        "number": number,
    }


def target_occupied(client: GitHubClient, upstream_repo: str, target_path: str) -> bool | None:
    """Return True/False when known; None when occupancy cannot be established."""
    owner, _, name = upstream_repo.partition("/")
    try:
        if client.path_occupied_on_default(owner, name, target_path):
            return True
        q = f"repo:{upstream_repo} is:pr is:open {target_path}"
        raw = client.get("/search/issues", params={"q": q, "per_page": 5})
        if not isinstance(raw, dict) or "total_count" not in raw:
            return None
        return (raw.get("total_count") or 0) > 0
    except Exception:
        log.warning("Occupancy check unavailable; fail closed.")
        return None


def _approved_content_hash(entry: dict[str, Any] | None) -> str | None:
    if not entry:
        return None
    digest = entry.get("content_sha256") or entry.get("verified_sha256")
    if isinstance(digest, str) and SHA256.fullmatch(digest) and entry.get("verified") is True:
        return digest
    return None


def _live_head_digest(
    client: GitHubClient,
    config: dict[str, Any],
    *,
    head: str,
    target: str,
) -> tuple[str | None, str]:
    owner, repo, branch = parse_head_ref(head, config)
    tip = client.get(f"/repos/{owner}/{repo}/branches/{branch}")
    if not isinstance(tip, dict):
        return None, "Head branch tip unavailable."
    sha = ((tip.get("commit") or {}).get("sha")) or ""
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        return None, "Head tip SHA unavailable."
    try:
        raw, _blob = client.get_content_bytes(owner, repo, target, sha)
    except Exception:
        return None, "Prepared file bytes unavailable on head tip."
    return hashlib.sha256(raw).hexdigest(), "ok"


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
    content_sha256: str | None = None,
    verified: bool = False,
    entry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Open a prepared, pre-approved upstream submission from a fork head.

    Requires CROSS_REPO_TOKEN, free occupancy, exact approved content hash with a
    recorded verification, and post-create exact-receipt confirmation. Off by
    default; never duplicates an occupied target.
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
                "Default GITHUB_TOKEN cannot write to other repositories."
            ),
            "target": target,
            "upstream": public_up,
        }

    if not CHILD_PATH.fullmatch(target or ""):
        return {
            "ok": False,
            "implemented": True,
            "reason": "Target path is not an allowed proofs/reductions Lean path.",
            "target": target,
            "upstream": public_up,
        }

    approved = _approved_content_hash(
        entry
        or {
            "content_sha256": content_sha256,
            "verified": verified,
        }
    )
    if not approved:
        return {
            "ok": False,
            "implemented": True,
            "reason": (
                "Prepared submission requires content_sha256 and verified=true "
                "for the exact approved bytes."
            ),
            "target": target,
            "upstream": public_up,
        }

    occupied = target_occupied(client, upstream_repo, target)
    if occupied is None:
        return {
            "ok": False,
            "implemented": True,
            "reason": "Occupancy unknown; refuse submission.",
            "target": target,
            "upstream": public_up,
        }
    if occupied:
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

    live_digest, digest_reason = _live_head_digest(client, config, head=head, target=target)
    if live_digest is None:
        return {
            "ok": False,
            "implemented": True,
            "reason": digest_reason,
            "target": target,
            "upstream": public_up,
            "head": head,
        }
    if live_digest != approved:
        return {
            "ok": False,
            "implemented": True,
            "reason": "Live head bytes do not match the approved content_sha256.",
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
    verified_pr = client.get_pull(owner, name, number)
    if not verified_pr:
        return {
            "ok": False,
            "implemented": True,
            "reason": "PR create appeared to succeed but read-back failed",
            "number": number,
            "target": target,
            "upstream": public_up,
        }

    from .watcher import has_official_receipt

    author = config.get("owner_login") or "ilakkmanoharan"
    receipt_url = verified_pr.get("html_url") or f"https://github.com/{upstream_repo}/pull/{number}"
    if not has_official_receipt(
        client,
        receipt_url,
        child_target=target,
        upstream_repo=upstream_repo,
        author=author,
        source_sha256=approved,
    ):
        return {
            "ok": False,
            "implemented": True,
            "reason": "Created PR did not satisfy exact receipt identity for approved bytes.",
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
        "url": verified_pr.get("html_url"),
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
        return False, f"Prepared file `{target}` is missing on head `{owner}/{repo}:{branch}`."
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

    Requires parent merged (when parent_pr is set), free child, and
    content_sha256+verified. A separate hourly assistant may also submit
    official proofs — this path stays off by default and never duplicates.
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
            "ok": False,
        }

        if not _approved_content_hash(entry):
            row.update(
                {
                    "skipped": True,
                    "reason": "Missing content_sha256 with verified=true; refuse.",
                }
            )
            results.append(row)
            continue

        if parent_pr and not parent_is_merged(client, parent_pr):
            row.update({"skipped": True, "reason": "Parent is not merged."})
            results.append(row)
            continue

        free, child = _child_is_free_for_target(children, target)
        if children and not free:
            status = (child or {}).get("status") or "unknown"
            row.update(
                {
                    "skipped": True,
                    "reason": f"Child is not free (status={status}); never duplicate.",
                }
            )
            results.append(row)
            continue
        if not children:
            if parent_pr:
                pass
            elif not any(
                (a.get("child_target") or "") == target
                for a in parent_alerts
            ):
                row.update(
                    {
                        "skipped": True,
                        "reason": "No free-child parent-watch match for this target.",
                    }
                )
                results.append(row)
                continue

        occupied = target_occupied(client, upstream, target)
        if occupied is None:
            row.update({"skipped": True, "reason": "Occupancy unknown; refuse submission."})
            results.append(row)
            continue
        if occupied:
            row.update({"skipped": True, "reason": "Target occupied; never duplicate."})
            results.append(row)
            continue

        head_ok, head_reason = prepared_file_on_head(client, config, head=head, target=target)
        if not head_ok:
            row.update({"reason": head_reason})
            results.append(row)
            continue

        live_digest, digest_reason = _live_head_digest(client, config, head=head, target=target)
        approved = _approved_content_hash(entry)
        if live_digest is None or approved is None or live_digest != approved:
            row.update(
                {
                    "reason": digest_reason
                    if live_digest is None
                    else "Live head bytes do not match the approved content_sha256.",
                }
            )
            results.append(row)
            continue

        gate = check_action("open_prepared_submission", config)
        if not gate.allowed:
            row.update(
                {
                    "dry_run": True,
                    "would_submit": True,
                    "reason": gate.reason,
                    "report": (
                        f"Would submit `{target}` from `{head}` to `{public_up}` "
                        f"titled {title!r} (hash verified; still off by default)."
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
            entry=entry,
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
            results.append({"skipped": True, "reason": "protected", "repo": redact_repo(config, f.get("repo") or ""), "number": int(f.get("number") or 0)})
            continue
        kind = f.get("kind")
        repo = f.get("repo") or ""
        number = int(f.get("number") or 0)
        pr = prs_by_key.get((repo, number)) or {}
        if kind == "draft_ready":
            results.append(mark_draft_ready(client, config, repo, number))
        elif kind == "stale_or_conflict":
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
