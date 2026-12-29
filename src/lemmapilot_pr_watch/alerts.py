"""Batched alerts: job summary, deduplicated tracking issue, optional email."""

from __future__ import annotations

import hashlib
import logging
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from .config import redact_repo
from .github_client import GitHubClient

log = logging.getLogger(__name__)

MARKER_BEGIN = "<!-- lemmapilot-pr-watch:begin -->"
MARKER_END = "<!-- lemmapilot-pr-watch:end -->"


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


def render_batch(
    findings: list[dict[str, Any]],
    *,
    parent_alerts: list[dict[str, Any]] | None = None,
    run_kind: str = "scan",
    config: dict[str, Any] | None = None,
) -> str:
    """One batched alert body with exact blocker and next action per item."""
    config = config or {}
    lines = [
        f"## LemmaPilot PR-Watch — {run_kind}",
        "",
        f"Items: **{len(findings)}** findings, **{len(parent_alerts or [])}** parent-watch alerts.",
        "",
    ]
    if parent_alerts:
        lines.append("### Parent-merge watch")
        lines.append("")
        for a in parent_alerts:
            lines.append(f"- **P0** parent `{a.get('parent_ref')}` → child `{a.get('child_target')}`")
            lines.append(f"  - Blocker: {a.get('blocker')}")
            lines.append(f"  - Next: {a.get('next_action')}")
        lines.append("")

    if not findings:
        lines.append("No readiness findings in this run.")
        return "\n".join(lines)

    lines.append("### Findings")
    lines.append("")
    for f in findings:
        repo = redact_repo(config, str(f.get("repo") or ""))
        lines.append(
            f"- **{f.get('severity')}** `{f.get('priority_tag')}` "
            f"[{repo}#{f.get('number')}]({f.get('url')}) — `{f.get('kind')}`"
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


def upsert_tracking_issue(
    client: GitHubClient,
    config: dict[str, Any],
    body: str,
    *,
    dry_run: bool = True,
) -> dict[str, Any] | None:
    """Single deduplicated tracking issue in the watch repo."""
    watch = config.get("watch_repo") or "ilakkmanoharan/LemmaPilot-PR-Watch-Grok"
    owner, _, repo = watch.partition("/")
    title = (config.get("alerts") or {}).get("tracking_issue_title") or "LemmaPilot PR-Watch — active blockers"
    labels = (config.get("alerts") or {}).get("tracking_issue_labels") or ["pr-watch"]

    wrapped = f"{MARKER_BEGIN}\n{body}\n{MARKER_END}\n"
    existing = client.list_open_issues_by_title(owner, repo, title)
    match = None
    for issue in existing:
        if issue.get("title") == title:
            match = issue
            break

    if dry_run:
        log.info("dry-run: would %s tracking issue %r", "update" if match else "create", title)
        return {"dry_run": True, "number": (match or {}).get("number"), "title": title, "body": wrapped}

    if match:
        return client.update_issue(owner, repo, int(match["number"]), body=wrapped)
    return client.create_issue(owner, repo, title=title, body=wrapped, labels=labels)


def send_optional_email(body: str, config: dict[str, Any]) -> bool:
    """
    Optional email channel — configured only through repository secrets.
    Never logs the recipient address.
    """
    alerts = config.get("alerts") or {}
    if not alerts.get("email_enabled"):
        return False
    to_addr = os.environ.get("ALERT_EMAIL_TO")
    if not to_addr:
        log.warning("email_enabled but ALERT_EMAIL_TO secret missing")
        return False
    host = os.environ.get("ALERT_SMTP_HOST")
    port = int(os.environ.get("ALERT_SMTP_PORT") or "587")
    user = os.environ.get("ALERT_SMTP_USER")
    password = os.environ.get("ALERT_SMTP_PASSWORD")
    from_addr = os.environ.get("ALERT_EMAIL_FROM") or user
    if not all([host, user, password, from_addr]):
        log.warning("email channel incompletely configured; skipping send")
        return False

    msg = EmailMessage()
    msg["Subject"] = "LemmaPilot PR-Watch alert batch"
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg.set_content(body)

    with smtplib.SMTP(host, port, timeout=60) as smtp:
        smtp.starttls()
        smtp.login(user, password)
        smtp.send_message(msg)
    log.info("alert email sent (recipient redacted)")
    return True


def deliver(
    client: GitHubClient,
    config: dict[str, Any],
    findings: list[dict[str, Any]],
    parent_alerts: list[dict[str, Any]],
    *,
    run_kind: str,
    write_issue: bool = True,
) -> str:
    body = render_batch(findings, parent_alerts=parent_alerts, run_kind=run_kind, config=config)
    write_job_summary(body)
    dry = bool((config.get("actions") or {}).get("dry_run", True))
    if write_issue:
        upsert_tracking_issue(client, config, body, dry_run=dry)
    try:
        send_optional_email(body, config)
    except Exception as exc:  # noqa: BLE001
        log.warning("email delivery failed: %s", exc)
    return body
