"""Public export is an allowlist, never a copy of private or unknown data."""
from __future__ import annotations

import json
import re
from typing import Any

PRIVATE_PLACEHOLDER = "<private-repo>"
PRIVATE_URL_PLACEHOLDER = "https://github.com/<private-repo>"
PRIVATE_TITLE_PLACEHOLDER = "<private-pr-title>"
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
CI_STATES = {"success", "failure", "pending", "unknown"}
PRIORITIES = {"yang-mills", "bsd", "collatz", "other"}
KINDS = {
    "protected_pr", "draft_ready", "ci_failing", "stale_or_conflict",
    "unanswered_review", "format_proposal_check", "schema_verify_review",
    "merger_rejected", "verified_unsubmitted", "missing_lineage",
}
# No source-derived title/body, SHA, paths, branch/label, opinions, reviewer identities,
# free-form error, query, or private identifiers enter a public export.


def private_repos(config: dict[str, Any]) -> list[str]:
    return list(config.get("_private_watch_repos") or [])


def is_private_repo(config: dict[str, Any], repo: str | None) -> bool:
    return bool(repo and (repo == PRIVATE_PLACEHOLDER or
                          repo.casefold() in {x.casefold() for x in private_repos(config)}))


def configured_public(config: dict[str, Any], repo: str | None) -> bool:
    if not isinstance(repo, str) or not REPO.fullmatch(repo) or is_private_repo(config, repo):
        return False
    names = list(config.get("owner_repos") or [])
    names += [x.get("repo") for x in config.get("upstreams") or [] if isinstance(x, dict)]
    return repo.casefold() in {x.casefold() for x in names if isinstance(x, str)}


def redact_repo(config: dict[str, Any], repo: str | None) -> str:
    return repo if configured_public(config, repo) else PRIVATE_PLACEHOLDER


def redact_text(config: dict[str, Any], text: str | None) -> str:
    """Defense in depth for already public text; not a private-data sanitizer."""
    out = str(text or "")
    for repo in private_repos(config):
        pattern = rf"(?:https?://(?:api\.)?github\.com/(?:repos/)?)?{re.escape(repo)}(?:/[^\s\)\]\"']*|#\d+)?"
        out = re.sub(pattern, PRIVATE_PLACEHOLDER, out, flags=re.I)
    return out


def public_url(config: dict[str, Any], repo: str | None, number: int | None = None, url: str | None = None) -> str:
    # Never trust a provided URL's host/path or query.
    if configured_public(config, repo) and type(number) is int and number > 0:
        return f"https://github.com/{repo}/pull/{number}"
    return PRIVATE_URL_PLACEHOLDER


def _enum(value: Any, allowed: set[str], default: str) -> str:
    return value if isinstance(value, str) and value in allowed else default


def public_safe_pr(config: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    repo, number = entry.get("repo"), entry.get("number")
    # _public_observed can only come from the live public repository/head visibility gate.
    # Legacy ledger rows without that gate are not safe to re-export.
    if (entry.get("private") is not False or entry.get("_public_observed") is not True
            or not configured_public(config, repo)
            or (entry.get("head_repo") and is_private_repo(config, entry["head_repo"]))
            or type(number) is not int or number <= 0):
        return {"private": True, "repo": PRIVATE_PLACEHOLDER,
                "url": PRIVATE_URL_PLACEHOLDER, "title": PRIVATE_TITLE_PLACEHOLDER}
    raw_ci = entry.get("ci") or {}
    ci = raw_ci.get("state") if isinstance(raw_ci, dict) else raw_ci
    return {
        "_public_observed": True, "private": False, "repo": repo, "number": number,
        "url": public_url(config, repo, number),
        "title": "Public pull request",  # deliberately not source-derived
        "priority_tag": _enum(entry.get("priority_tag"), PRIORITIES, "other"),
        "is_draft": entry.get("is_draft") is True,
        "state": _enum(entry.get("state"), {"open", "closed"}, "unknown"),
        "merged": entry.get("merged") is True,
        "ci": {"state": _enum(ci, CI_STATES, "unknown")},
        "merger_verdict": _enum(entry.get("merger_verdict"), {"accepted", "rejected", "rejected_sorryAx"}, "unknown"),
    }


def public_safe_finding(config: dict[str, Any], finding: dict[str, Any]) -> dict[str, Any]:
    common = public_safe_pr(config, finding)
    if common["private"]:
        return common
    kind = _enum(finding.get("kind"), KINDS, "unknown")
    return {**common,
            "kind": kind,
            "severity": _enum(finding.get("severity"), {"P0", "P1", "P2"}, "P2"),
            "protected": finding.get("protected") is True,
            "blocker": "Review the public pull request and current evidence.",
            "next_action": "Reconcile in the authorized hourly worker; no automatic write."}


def public_safe_structure(config: dict[str, Any], data: Any) -> Any:
    """Project recognized records; drop arbitrary metadata, free text and unknown keys."""
    if isinstance(data, list):
        rows = [public_safe_structure(config, v) for v in data]
        return [v for v in rows if v is not None and not (isinstance(v, dict) and v.get("private") is True)]
    if not isinstance(data, dict):
        return None
    if "repo" in data:
        return public_safe_finding(config, data) if "kind" in data else public_safe_pr(config, data)
    if "parent_ref" in data:
        # Registration metadata may be sourced from an undisclosed private map.
        # No target, ref, receipt or derived detail is published.
        return None
    # Accept only known container keys; reconstruct counts from already-safe rows.
    out = {}
    for key in ("prs", "findings", "parent_watch", "priority_prs", "draft_prs"):
        if isinstance(data.get(key), list):
            out[key] = public_safe_structure(config, data[key])
    if "counts" in data:
        out["counts"] = {key: len(out.get(key, [])) for key in ("priority_prs", "draft_prs", "findings")}
    return out


def contains_private_leak(config: dict[str, Any], text: str) -> list[str]:
    blob = (text or "").casefold()
    return [repo for repo in private_repos(config) if repo.casefold() in blob]


def assert_no_private_leak(config: dict[str, Any], payload: Any, *, context: str = "") -> None:
    blob = json.dumps(payload, sort_keys=True) if isinstance(payload, (dict, list)) else str(payload)
    if contains_private_leak(config, blob):
        # Neither raw identifiers nor untrusted context can be included in errors.
        raise AssertionError("Private data detected; public export refused.")
