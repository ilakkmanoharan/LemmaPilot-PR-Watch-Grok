"""Batched alerts: job summary, sectioned tracking issue, optional email."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from .github_client import GitHubClient
from .privacy import public_safe_finding, public_url, redact_repo, redact_text

log = logging.getLogger(__name__)

MARKER_BEGIN = "<!-- lemmapilot-pr-watch:begin -->"
MARKER_END = "<!-- lemmapilot-pr-watch:end -->"
SECTION_BEGIN = "<!-- lemmapilot-section:{kind} -->"
SECTION_END = "<!-- /lemmapilot-section:{kind} -->"
EMAIL_FP_MARKER = "<!-- lemmapilot-email-fp:{fp} -->"
ISSUE_BODY_MAX = 55_000  # leave headroom under GitHub's 65536 limit


def finding_fingerprint(finding: dict[str, Any]) -> str:
    raw = "|".join(
        [
            str(finding.get("kind") or ""),
            str(finding.get("repo") or ""),
            str(finding.get("number") or ""),
            str(finding.get("blocker") or ""),
        ]
    )
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def batch_fingerprint(
    findings: list[dict[str, Any]],
    parent_alerts: list[dict[str, Any]] | None = None,
) -> str:
    parts = [finding_fingerprint(f) for f in findings]
    for a in parent_alerts or []:
        parts.append(
            hashlib.sha256(
                f"{a.get('parent_ref')}|{a.get('child_target')}|{a.get('blocker')}".encode()
            ).hexdigest()[:12]
        )
    return hashlib.sha256("|".join(sorted(parts)).encode()).hexdigest()[:24]


def render_batch(
    findings: list[dict[str, Any]],
    *,
    parent_alerts: list[dict[str, Any]] | None = None,
    run_kind: str = "scan",
    config: dict[str, Any] | None = None,
) -> str:
    """One batched alert body with exact blocker and next action per item."""
    config = config or {}
    safe_findings = [v for f in findings if not (v := public_safe_finding(config, f))["private"]]
    parent_alerts = []  # private registration-derived metadata stays in the canonical private worker
    lines = [
        f"### Run: `{run_kind}`",
        "",
        f"Items: **{len(safe_findings)}** findings, **{len(parent_alerts or [])}** parent-watch alerts.",
        "",
    ]
    if parent_alerts:
        lines.append("#### Parent-merge watch")
        lines.append("")
        for a in parent_alerts:
            parent_ref = redact_text(config, str(a.get("parent_ref") or ""))
            child = redact_text(config, str(a.get("child_target") or ""))
            lines.append(f"- **P0** (`{a.get('source', 'manual')}`) parent `{parent_ref}` → child `{child}`")
            lines.append(f"  - Blocker: {redact_text(config, a.get('blocker'))}")
            lines.append(f"  - Next: {redact_text(config, a.get('next_action'))}")
        lines.append("")

    if not safe_findings:
        lines.append("No readiness findings in this run.")
    else:
        lines.append("#### Findings")
        lines.append("")
        for f in safe_findings:
            repo = f.get("repo") or ""
            url = f.get("url") or public_url(config, repo, f.get("number"))
            # Never link a private URL even if somehow present
            if "<private-repo>" in repo or "<private-repo>" in (url or ""):
                link = f"`{repo}#{f.get('number')}`"
            else:
                link = f"[{repo}#{f.get('number')}]({url})"
            lines.append(
                f"- **{f.get('severity')}** `{f.get('priority_tag')}` "
                f"{link} — `{f.get('kind')}`"
            )
            lines.append(f"  - Blocker: {f.get('blocker')}")
            lines.append(f"  - Next: {f.get('next_action')}")
            if f.get("protected"):
                lines.append("  - Protected: no automatic action.")
        lines.append("")
    lines.append("Findings persist until resolved. Outreach/X posts remain drafts only.")
    return "\n".join(lines)


def write_job_summary(body: str, path: str | Path | None = None) -> None:
    summary_path = path or os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        log.info("No GITHUB_STEP_SUMMARY; printing alert batch to stdout")
        print(body)
        return
    with open(summary_path, "a", encoding="utf-8") as fh:
        fh.write(body)
        fh.write("\n")


def _upsert_section(existing_body: str, run_kind: str, section_body: str) -> str:
    begin = SECTION_BEGIN.format(kind=run_kind)
    end = SECTION_END.format(kind=run_kind)
    block = f"{begin}\n{section_body}\n{end}"
    if begin in existing_body and end in existing_body:
        pre, _, rest = existing_body.partition(begin)
        _, _, post = rest.partition(end)
        return f"{pre}{block}{post}"
    # Append inside outer markers if present
    if MARKER_BEGIN in existing_body and MARKER_END in existing_body:
        pre, _, rest = existing_body.partition(MARKER_BEGIN)
        mid, _, post = rest.partition(MARKER_END)
        return f"{pre}{MARKER_BEGIN}\n{mid.rstrip()}\n\n{block}\n{MARKER_END}{post}"
    return f"{MARKER_BEGIN}\n# LemmaPilot PR-Watch — active blockers\n\n{block}\n{MARKER_END}\n"


def _cap_body(body: str, limit: int = ISSUE_BODY_MAX) -> str:
    if len(body) <= limit:
        return body
    truncated = body[: limit - 80]
    return truncated + "\n\n… truncated to stay under GitHub issue body limit.\n"


def upsert_tracking_issue(
    client: GitHubClient,
    config: dict[str, Any],
    section_body: str,
    *,
    run_kind: str,
    email_fp: str | None = None,
    write: bool = True,
) -> dict[str, Any] | None:
    """Tracking issue writes are intentionally disabled in this reference observer."""
    return {"dry_run": True, "reason": "Canonical hourly worker owns notifications."}


def load_email_state(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_email_state(path: str | Path, state: dict[str, Any]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def should_send_email(
    *,
    run_kind: str,
    fp: str,
    state: dict[str, Any],
) -> bool:
    """Email only when findings change, or always on daily digest."""
    if run_kind in {"daily", "daily-digest"}:
        return True
    return (state.get("last_email_fp_by_kind") or {}).get(run_kind) != fp


def send_optional_email(body: str, config: dict[str, Any]) -> bool:
    # No independent sender, even if SMTP secrets or flags exist.
    return False


def deliver(
    issue_client: GitHubClient,
    config: dict[str, Any],
    findings: list[dict[str, Any]],
    parent_alerts: list[dict[str, Any]],
    *,
    run_kind: str,
    write_issue: bool = True,
    email_state_path: str | Path | None = None,
) -> str:
    """Render public-safe local output only; no email, issue or cache mutation."""
    body = render_batch(findings, parent_alerts=[], run_kind=run_kind, config=config)
    write_job_summary(body)
    return body
