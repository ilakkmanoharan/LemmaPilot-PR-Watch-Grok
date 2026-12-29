"""Batched alerts: job summary, sectioned tracking issue, optional email."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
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
EMAIL_FP_MARKER = "<!-- lemmapilot-email-fp:{kind}:{fp} -->"
EMAIL_FP_RE = re.compile(r"<!-- lemmapilot-email-fp:([A-Za-z0-9_-]+):([a-f0-9]+) -->")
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
    from .privacy import public_safe_parent_alert

    config = config or {}
    safe_findings = [
        f for f in (public_safe_finding(config, row) for row in findings) if not f.get("private")
    ]
    safe_parents = [
        a
        for a in (public_safe_parent_alert(config, row) for row in (parent_alerts or []))
        if a
    ]
    lines = [
        f"### Run: `{run_kind}`",
        "",
        f"Items: **{len(safe_findings)}** findings, **{len(safe_parents)}** parent-watch alerts.",
        "",
    ]
    if safe_parents:
        lines.append("#### Parent-merge watch")
        lines.append("")
        for a in safe_parents:
            parent_ref = a.get("parent_ref") or ""
            child = a.get("child_target") or ""
            sev = a.get("severity") or ("P0" if a.get("prepared") else "P2")
            source = a.get("source") or "manual"
            lines.append(f"- **{sev}** (`{source}`) parent `{parent_ref}` → child `{child}`")
            lines.append(f"  - Blocker: {a.get('blocker') or ''}")
            lines.append(f"  - Next: {a.get('next_action') or ''}")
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
    """
    Single tracking issue with per-run-kind sections so priority/hourly/daily
    do not clobber each other. Alert issue writes are independent of action dry-run.
    """
    watch = config.get("watch_repo") or "ilakkmanoharan/LemmaPilot-PR-Watch-Grok"
    owner, _, repo = watch.partition("/")
    title = (config.get("alerts") or {}).get("tracking_issue_title") or "LemmaPilot PR-Watch — active blockers"
    labels = (config.get("alerts") or {}).get("tracking_issue_labels") or ["pr-watch"]

    existing = client.list_open_issues_by_title(owner, repo, title)
    match = next((i for i in existing if i.get("title") == title), None)
    prev_body = ""
    if match:
        full = client.get(f"/repos/{owner}/{repo}/issues/{int(match['number'])}")
        prev_body = (full or {}).get("body") or match.get("body") or ""

    new_body = _upsert_section(prev_body or f"{MARKER_BEGIN}\n# LemmaPilot PR-Watch — active blockers\n{MARKER_END}\n", run_kind, section_body)
    if email_fp:
        # Keep one fingerprint marker per run kind so priority/hourly do not clobber.
        def _keep(match: re.Match[str]) -> str:
            return "" if match.group(1) == run_kind else match.group(0)

        new_body = EMAIL_FP_RE.sub(_keep, new_body)
        # Drop legacy single-fp markers from earlier versions.
        new_body = re.sub(r"<!-- lemmapilot-email-fp:[a-f0-9]+ -->", "", new_body)
        new_body = new_body.replace(
            MARKER_END,
            f"{EMAIL_FP_MARKER.format(kind=run_kind, fp=email_fp)}\n{MARKER_END}",
        )
    new_body = _cap_body(new_body)

    if not write:
        log.info("tracking issue write skipped (write=false)")
        return {"dry_run": True, "number": (match or {}).get("number"), "title": title, "body": new_body}

    if match:
        return client.update_issue(owner, repo, int(match["number"]), body=new_body)
    return client.create_issue(owner, repo, title=title, body=new_body, labels=labels)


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


def fingerprints_from_issue_body(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in EMAIL_FP_RE.finditer(body or ""):
        out[m.group(1)] = m.group(2)
    return out


def last_fp_for_kind(state: dict[str, Any], run_kind: str) -> str | None:
    by_kind = state.get("last_email_fp_by_kind") or {}
    if isinstance(by_kind, dict) and by_kind.get(run_kind):
        return str(by_kind.get(run_kind))
    # Legacy single fingerprint: only reuse when the previous send was this kind.
    if state.get("last_email_run_kind") == run_kind and state.get("last_email_fp"):
        return str(state.get("last_email_fp"))
    return None


def should_send_email(
    *,
    run_kind: str,
    fp: str,
    state: dict[str, Any],
) -> bool:
    """Email only when this run kind's findings change, or always on daily digest."""
    if run_kind in {"daily", "daily-digest"}:
        return True
    return last_fp_for_kind(state, run_kind) != fp


def send_optional_email(body: str, config: dict[str, Any]) -> bool:
    alerts = config.get("alerts") or {}
    if not alerts.get("email_enabled"):
        return False
    to_addr = os.environ.get("ALERT_EMAIL_TO")
    if not to_addr:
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
    issue_client: GitHubClient,
    config: dict[str, Any],
    findings: list[dict[str, Any]],
    parent_alerts: list[dict[str, Any]],
    *,
    run_kind: str,
    write_issue: bool = True,
    email_state_path: str | Path | None = None,
) -> str:
    """
    Deliver alerts. Tracking issue uses issue_client (repo GITHUB_TOKEN).
    Action dry_run does NOT suppress issue writes.
    """
    body = render_batch(findings, parent_alerts=parent_alerts, run_kind=run_kind, config=config)
    write_job_summary(body)
    fp = batch_fingerprint(findings, parent_alerts)

    # Read previous per-kind fingerprints from the tracking issue BEFORE updating it.
    issue_fps: dict[str, str] = {}
    if write_issue:
        watch = config.get("watch_repo") or "ilakkmanoharan/LemmaPilot-PR-Watch-Grok"
        owner, _, repo = watch.partition("/")
        title = (config.get("alerts") or {}).get("tracking_issue_title") or "LemmaPilot PR-Watch — active blockers"
        existing = issue_client.list_open_issues_by_title(owner, repo, title)
        match = next((i for i in existing if i.get("title") == title), None)
        if match:
            full = issue_client.get(f"/repos/{owner}/{repo}/issues/{int(match['number'])}")
            issue_fps = fingerprints_from_issue_body((full or {}).get("body") or match.get("body") or "")
        upsert_tracking_issue(
            issue_client,
            config,
            body,
            run_kind=run_kind,
            email_fp=fp,
            write=True,
        )

    state_path = Path(email_state_path or "artifacts/alert_state.json")
    state = load_email_state(state_path)
    by_kind = dict(state.get("last_email_fp_by_kind") or {})
    # Tracking-issue markers survive cache misses and keep per-kind dedupe.
    for kind, stored in issue_fps.items():
        by_kind.setdefault(kind, stored)
    state["last_email_fp_by_kind"] = by_kind
    if should_send_email(run_kind=run_kind, fp=fp, state=state):
        try:
            if send_optional_email(body, config):
                by_kind[run_kind] = fp
                state["last_email_fp_by_kind"] = by_kind
                state["last_email_fp"] = fp
                state["last_email_run_kind"] = run_kind
                save_email_state(state_path, state)
        except Exception as exc:  # noqa: BLE001
            log.warning("email delivery failed: %s", exc)
    else:
        log.info("email skipped (unchanged fingerprint for %s; not daily digest)", run_kind)
        seen = dict(state.get("last_seen_fp_by_kind") or {})
        seen[run_kind] = fp
        save_email_state(state_path, {**state, "last_seen_fp_by_kind": seen, "last_seen_fp": fp})
    # Always persist the latest per-kind seen fingerprint so the next cache restore updates.
    latest = load_email_state(state_path)
    seen = dict(latest.get("last_seen_fp_by_kind") or {})
    seen[run_kind] = fp
    save_email_state(
        state_path,
        {**latest, "last_seen_fp_by_kind": seen, "last_email_fp_by_kind": latest.get("last_email_fp_by_kind") or by_kind},
    )
    return body
