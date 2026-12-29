"""Public export is an allowlist, never a copy of private or unknown data."""
from __future__ import annotations

import json
import re
from typing import Any

PRIVATE_PLACEHOLDER = "<private-repo>"
PRIVATE_URL_PLACEHOLDER = "https://github.com/<private-repo>"
PRIVATE_TITLE_PLACEHOLDER = "<private-pr-title>"
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
REF = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")
CHILD_PATH = re.compile(r"^(?:proofs|reductions)/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.lean$")
PARENT_REF = re.compile(r"^([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#([1-9][0-9]*)$")
CI_STATES = {"success", "failure", "pending", "unknown"}
PRIORITIES = {"yang-mills", "bsd", "collatz", "other"}
KINDS = {
    "protected_pr",
    "draft_ready",
    "ci_failing",
    "stale_or_conflict",
    "unanswered_review",
    "format_proposal_check",
    "schema_verify_review",
    "merger_rejected",
    "verified_unsubmitted",
    "missing_lineage",
    "missing_accompanying_paper",
    "occupancy_unverified",
    "unknown",
}
ACTION_KEYS = {
    "ok",
    "dry_run",
    "skipped",
    "would_submit",
    "reason",
    "implemented",
    "verified",
    "eligible",
    "repo",
    "number",
    "upstream",
    "target",
    "head",
    "title",
    "report",
}


def private_repos(config: dict[str, Any]) -> list[str]:
    return list(config.get("_private_watch_repos") or [])


def is_private_repo(config: dict[str, Any], repo: str | None) -> bool:
    return bool(
        repo
        and (
            repo == PRIVATE_PLACEHOLDER
            or repo.casefold() in {x.casefold() for x in private_repos(config)}
        )
    )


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
        pattern = (
            rf"(?:https?://(?:api\.)?github\.com/(?:repos/)?)?{re.escape(repo)}"
            rf"(?:/[^\s\)\]\"']*|#\d+)?"
        )
        out = re.sub(pattern, PRIVATE_PLACEHOLDER, out, flags=re.I)
    return out


def public_url(
    config: dict[str, Any],
    repo: str | None,
    number: int | None = None,
    url: str | None = None,
) -> str:
    del url  # Never trust a provided URL's host/path or query.
    if configured_public(config, repo) and type(number) is int and number > 0:
        return f"https://github.com/{repo}/pull/{number}"
    return PRIVATE_URL_PLACEHOLDER


def _enum(value: Any, allowed: set[str], default: str) -> str:
    return value if isinstance(value, str) and value in allowed else default


def _safe_ref(value: Any) -> str | None:
    if isinstance(value, str) and REF.fullmatch(value) and ".." not in value:
        return value
    return None


def _safe_text(config: dict[str, Any], value: Any, *, limit: int = 200) -> str:
    text = redact_text(config, str(value or "")).strip()
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


def _private_stub() -> dict[str, Any]:
    return {
        "private": True,
        "repo": PRIVATE_PLACEHOLDER,
        "url": PRIVATE_URL_PLACEHOLDER,
        "title": PRIVATE_TITLE_PLACEHOLDER,
    }


def public_safe_pr(config: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    repo, number = entry.get("repo"), entry.get("number")
    # _public_observed can only come from the live public repository/head visibility gate.
    if (
        entry.get("private") is not False
        or entry.get("_public_observed") is not True
        or not configured_public(config, repo)
        or (entry.get("head_repo") and is_private_repo(config, entry["head_repo"]))
        or type(number) is not int
        or number <= 0
    ):
        return _private_stub()
    raw_ci = entry.get("ci") or {}
    ci = raw_ci.get("state") if isinstance(raw_ci, dict) else raw_ci
    title = _safe_text(config, entry.get("title"), limit=200) or "Public pull request"
    out: dict[str, Any] = {
        "_public_observed": True,
        "private": False,
        "repo": repo,
        "number": number,
        "url": public_url(config, repo, number),
        "title": title,
        "priority_tag": _enum(entry.get("priority_tag"), PRIORITIES, "other"),
        "is_draft": entry.get("is_draft") is True,
        "state": _enum(entry.get("state"), {"open", "closed"}, "unknown"),
        "merged": entry.get("merged") is True,
        "ci": {"state": _enum(ci, CI_STATES, "unknown")},
        "merger_verdict": _enum(
            entry.get("merger_verdict"),
            {"accepted", "rejected", "rejected_sorryAx"},
            "unknown",
        ),
    }
    head_ref = _safe_ref(entry.get("head_ref"))
    base_ref = _safe_ref(entry.get("base_ref"))
    if head_ref:
        out["head_ref"] = head_ref
    if base_ref:
        out["base_ref"] = base_ref
    # Intentionally omit: head_repo, head_sha, labels, files, body, batch_file_verdicts.
    return out


def public_safe_finding(config: dict[str, Any], finding: dict[str, Any]) -> dict[str, Any]:
    common = public_safe_pr(config, finding)
    if common["private"]:
        return common
    kind = _enum(finding.get("kind"), KINDS, "unknown")
    return {
        **common,
        "kind": kind,
        "severity": _enum(finding.get("severity"), {"P0", "P1", "P2"}, "P2"),
        "protected": finding.get("protected") is True,
        "blocker": _safe_text(config, finding.get("blocker"), limit=500)
        or "Review the public pull request and current evidence.",
        "next_action": _safe_text(config, finding.get("next_action"), limit=500)
        or "Reconcile manually; write actions stay opt-in and dry-run by default.",
    }


def public_safe_parent_alert(config: dict[str, Any], alert: dict[str, Any]) -> dict[str, Any] | None:
    parent = alert.get("parent_ref")
    if not isinstance(parent, str):
        return None
    m = PARENT_REF.fullmatch(parent)
    if not m or not configured_public(config, m.group(1)):
        return None
    target = alert.get("child_target")
    if target is not None:
        if not (isinstance(target, str) and CHILD_PATH.fullmatch(target)):
            # Unknown/private target metadata must not leak as a partial alert.
            return None
    out: dict[str, Any] = {
        "parent_ref": parent,
        "status": _safe_text(config, alert.get("status"), limit=64) if alert.get("status") else None,
        "severity": _enum(alert.get("severity"), {"P0", "P1", "P2"}, "P2") if alert.get("severity") else None,
        "prepared": alert.get("prepared") is True,
        "has_receipt": alert.get("has_receipt") is True,
        "blocker": _safe_text(config, alert.get("blocker"), limit=500),
        "next_action": _safe_text(config, alert.get("next_action"), limit=500),
    }
    if target:
        out["child_target"] = target
    if alert.get("source"):
        out["source"] = _safe_text(config, alert.get("source"), limit=64)
    return {k: v for k, v in out.items() if v is not None and v != ""}


def public_safe_action_result(config: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in ACTION_KEYS:
        if key not in result:
            continue
        val = result[key]
        if key in {"repo", "upstream"} and isinstance(val, str):
            out[key] = redact_repo(config, val)
        elif key == "target" and isinstance(val, str):
            out[key] = val if CHILD_PATH.fullmatch(val) else "<path>"
        elif key == "head" and isinstance(val, str):
            out[key] = val if _safe_ref(val.split(":")[-1] if ":" in val else val) else "<ref>"
        elif key in {"reason", "report", "title"} and isinstance(val, str):
            out[key] = _safe_text(config, val, limit=300)
        elif key == "number" and type(val) is int and val > 0:
            out[key] = val
        elif key in {"ok", "dry_run", "skipped", "would_submit", "implemented", "verified", "eligible"}:
            out[key] = bool(val)
    return out


def _is_action_result(data: dict[str, Any]) -> bool:
    markers = ("ok", "skipped", "would_submit", "dry_run", "eligible", "implemented")
    if not any(k in data for k in markers):
        return False
    if "kind" in data and ("blocker" in data or "next_action" in data):
        return False
    return any(k in data for k in ("repo", "upstream", "target", "reason", "report"))


def public_safe_structure(config: dict[str, Any], data: Any) -> Any:
    """Project recognized records; drop arbitrary metadata, free text and unknown keys."""
    if isinstance(data, list):
        rows = [public_safe_structure(config, v) for v in data]
        return [
            v
            for v in rows
            if v is not None and not (isinstance(v, dict) and v.get("private") is True)
        ]
    if not isinstance(data, dict):
        return None
    if "parent_ref" in data and "kind" not in data:
        return public_safe_parent_alert(config, data)
    # Action results often carry repo/number; classify them before PR projection.
    if _is_action_result(data):
        return public_safe_action_result(config, data)
    if "kind" in data and "repo" in data:
        return public_safe_finding(config, data)
    if "repo" in data and any(
        k in data for k in ("number", "is_draft", "priority_tag", "ci", "_public_observed")
    ):
        return public_safe_pr(config, data)
    out: dict[str, Any] = {}
    for key in (
        "prs",
        "findings",
        "parent_watch",
        "parent_children",
        "priority_prs",
        "draft_prs",
        "actions",
        "children",
        "alerts",
    ):
        if isinstance(data.get(key), list):
            out[key] = public_safe_structure(config, data[key])
    if "counts" in data:
        out["counts"] = {
            key: len(out.get(key, []))
            for key in ("priority_prs", "draft_prs", "findings", "parent_watch", "actions")
            if key in out or key in (data.get("counts") or {})
        }
        # Preserve numeric counts that do not embed identifiers.
        raw_counts = data.get("counts") if isinstance(data.get("counts"), dict) else {}
        for k, v in raw_counts.items():
            if k not in out["counts"] and type(v) in {int, float} and k in {
                "finding_kinds",
                "parent_alert_count",
            }:
                out["counts"][k] = int(v)
    if isinstance(data.get("finding_kinds"), dict):
        kinds = {
            _enum(k, KINDS, "unknown"): int(v)
            for k, v in data["finding_kinds"].items()
            if type(v) in {int, float}
        }
        out["finding_kinds"] = kinds
    if type(data.get("parent_alert_count")) in {int, float}:
        out["parent_alert_count"] = int(data["parent_alert_count"])
    return out


def contains_private_leak(config: dict[str, Any], text: str) -> list[str]:
    blob = (text or "").casefold()
    return [repo for repo in private_repos(config) if repo.casefold() in blob]


def assert_no_private_leak(config: dict[str, Any], payload: Any, *, context: str = "") -> None:
    del context
    blob = json.dumps(payload, sort_keys=True) if isinstance(payload, (dict, list)) else str(payload)
    if contains_private_leak(config, blob):
        raise AssertionError("Private data detected; public export refused.")
