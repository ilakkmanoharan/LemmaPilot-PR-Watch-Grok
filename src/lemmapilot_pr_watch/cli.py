"""CLI entry points for GitHub Actions and local runs."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .alerts import deliver
from .actions import apply_safe_actions_for_findings, process_prepared_submissions
from .classifier import sort_by_priority
from .config import cross_repo_token, load_config, local_repo_token
from .discovery import discover
from .github_client import GitHubClient, LOCAL_WATCH_REPO
from .ledger import content_hash, load_ledger, save_ledger, upsert_prs
from .owner_merge import run_owner_merge_sweep
from .outreach import write_drafts
from .privacy import assert_no_private_leak, public_safe_pr, public_safe_structure, redact_text
from .readiness import analyze
from .watcher import evaluate_registrations

log = logging.getLogger("lemmapilot_pr_watch")


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")


def _clients(config: dict[str, Any], *, allow_writes: bool = True) -> tuple[GitHubClient, GitHubClient]:
    """Return (cross_repo_client, issue_client).

    This observer cannot mutate other repositories, regardless of configuration.
    Only the explicitly scoped local token may update its own tracking issue.
    """
    disc = config.get("discovery") or {}
    kwargs = dict(
        respect_rate_limit=bool(disc.get("respect_rate_limit", True)),
        pause_seconds=float(disc.get("rate_limit_pause_seconds") or 2),
        redact_config=config,
    )
    cross = cross_repo_token() or local_repo_token()
    local = os.environ.get("GITHUB_TOKEN")
    local_issue_allowed = allow_writes and bool(local) and config.get("watch_repo") == LOCAL_WATCH_REPO
    # Prepared submission metadata belongs to the private central worker;
    # it must not become a public report or artifact.
    config["prepared_submissions"] = []
    return (GitHubClient(token=cross, allow_writes=False, **kwargs),
            GitHubClient(token=local, allow_writes=local_issue_allowed, **kwargs))


def _write_public_artifact(config: dict[str, Any], data: Any, path: Path) -> None:
    safe = public_safe_structure(config, data)
    assert_no_private_leak(config, safe, context=str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(safe, fh, indent=2, sort_keys=True)
        fh.write("\n")


def _compact_snapshot(config: dict[str, Any], entries: list[dict[str, Any]], findings: list[dict[str, Any]], parent_alerts: list[dict[str, Any]]) -> dict[str, Any]:
    """Reduced artifact volume: counts + redacted priority/draft summaries (no bodies)."""
    def slim(e: dict[str, Any]) -> dict[str, Any]:
        s = public_safe_pr(config, e)
        return {
            "repo": s.get("repo"),
            "number": s.get("number"),
            "title": s.get("title"),
            "url": s.get("url"),
            "priority_tag": s.get("priority_tag"),
            "is_draft": s.get("is_draft"),
            "ci": (s.get("ci") or {}).get("state"),
            "merger_verdict": s.get("merger_verdict"),
            "private": s.get("private"),
        }

    return {
        "priority_prs": [slim(e) for e in entries if e.get("is_priority")],
        "draft_prs": [slim(e) for e in entries if e.get("is_draft")],
        "finding_kinds": sorted({f.get("kind") for f in findings}),
        "parent_alert_count": len(parent_alerts),
        "counts": {
            "total": len(entries),
            "priority": sum(1 for e in entries if e.get("is_priority")),
            "drafts": sum(1 for e in entries if e.get("is_draft")),
            "findings": len(findings),
            "parent_alerts": len(parent_alerts),
        },
    }


def cmd_discover(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    cross_client, issue_client = _clients(config)
    priority_only = args.mode == "priority"
    entries = discover(cross_client, config, priority_only=priority_only, deep=True)
    if priority_only and not args.include_non_priority:
        entries = [e for e in entries if e.get("is_priority") or e.get("is_draft")]
    entries = sort_by_priority(entries, config)

    ledger = load_ledger(args.ledger)
    # Persist only public-safe PR views in any on-disk ledger
    ledger = upsert_prs(ledger, [public_safe_pr(config, e) for e in entries])
    findings = analyze(entries, config)
    parent_alerts = evaluate_registrations(cross_client, config, mode=args.mode)
    children = list(getattr(evaluate_registrations, "last_children", []) or [])
    ledger["findings"] = public_safe_structure(config, findings)
    ledger["parent_watch"] = public_safe_structure(config, parent_alerts)
    ledger["parent_children"] = public_safe_structure(config, children)
    ledger["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ledger["run_kind"] = args.mode
    ledger["version"] = 1
    ledger["content_hash"] = content_hash(ledger)

    artifact_dir = Path(args.artifact_dir or "artifacts")
    # Compact public artifacts only (no full bodies / private names)
    _write_public_artifact(config, _compact_snapshot(config, entries, findings, parent_alerts), artifact_dir / "snapshot.json")
    _write_public_artifact(
        config,
        {"findings": findings, "parent_watch": parent_alerts, "parent_children": children},
        artifact_dir / "findings.json",
    )

    if args.force_ledger_write:
        save_ledger(ledger, args.ledger, only_if_changed=False)
    log.info(
        "entries=%s findings=%s parent_alerts=%s hash=%s",
        len(entries),
        len(findings),
        len(parent_alerts),
        ledger["content_hash"][:12],
    )

    if args.actions:
        by_key = {(p["repo"], int(p["number"])): p for p in entries}
        action_results = apply_safe_actions_for_findings(cross_client, config, findings, by_key)
        action_results.extend(
            process_prepared_submissions(
                cross_client, config, children=children, parent_alerts=parent_alerts
            )
        )
        _write_public_artifact(config, action_results, artifact_dir / "actions.json")

    if args.owner_merge:
        merge_results = run_owner_merge_sweep(cross_client, config, entries, findings)
        _write_public_artifact(config, merge_results, artifact_dir / "owner_merge.json")

    if args.outreach_dir:
        # Drafts from redacted findings only
        write_drafts(public_safe_structure(config, findings), args.outreach_dir, config)
        # Scrub outreach files
        for p in Path(args.outreach_dir).glob("*.txt"):
            text = p.read_text(encoding="utf-8")
            p.write_text(redact_text(config, text), encoding="utf-8")
            assert_no_private_leak(config, p.read_text(encoding="utf-8"), context=str(p))

    deliver(
        issue_client,
        config,
        findings,
        parent_alerts,
        run_kind=args.mode,
        write_issue=args.tracking_issue,
        email_state_path=artifact_dir / "alert_state.json",
    )

    if args.print_priority:
        print("## Priority PRs")
        for e in entries:
            if not e.get("is_priority"):
                continue
            s = public_safe_pr(config, e)
            print(
                f"- [{s.get('priority_tag')}] {s.get('repo')}#{s.get('number')} "
                f"draft={s.get('is_draft')} ci={(s.get('ci') or {}).get('state')} "
                f"{s.get('title')}"
            )
    return 0


def cmd_classify(args: argparse.Namespace) -> int:
    from .classifier import classify_text

    config = load_config(args.config)
    text = args.text
    if args.file:
        text = Path(args.file).read_text(encoding="utf-8")
    result = classify_text(text or "", config)
    print(json.dumps({"tag": result.tag, "matched": result.matched_patterns}, indent=2))
    return 0


def cmd_digest(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    cross_client, issue_client = _clients(config)
    ledger = load_ledger(args.ledger)
    findings = ledger.get("findings") or []
    parent_alerts = ledger.get("parent_watch") or []
    artifact_dir = Path(args.artifact_dir or "artifacts")
    if not args.offline:
        entries = discover(cross_client, config, priority_only=False, deep=True)
        findings = analyze(entries, config)
        parent_alerts = evaluate_registrations(cross_client, config, mode="hourly")
        children = list(getattr(evaluate_registrations, "last_children", []) or [])
        _write_public_artifact(
            config,
            _compact_snapshot(config, entries, findings, parent_alerts),
            artifact_dir / "snapshot.json",
        )
        _write_public_artifact(
            config,
            {"findings": findings, "parent_watch": parent_alerts, "parent_children": children},
            artifact_dir / "findings.json",
        )
        if args.actions:
            prepared = process_prepared_submissions(
                cross_client, config, children=children, parent_alerts=parent_alerts
            )
            _write_public_artifact(config, prepared, artifact_dir / "prepared_submissions.json")
        if args.owner_merge:
            merge_results = run_owner_merge_sweep(cross_client, config, entries, findings)
            _write_public_artifact(config, merge_results, artifact_dir / "owner_merge.json")

    if args.outreach_dir:
        write_drafts(public_safe_structure(config, findings), args.outreach_dir, config)

    deliver(
        issue_client,
        config,
        findings,
        parent_alerts,
        run_kind="daily-digest",
        write_issue=args.tracking_issue,
        email_state_path=artifact_dir / "alert_state.json",
    )
    return 0


def cmd_parent_watch(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    cross_client, issue_client = _clients(config)
    alerts = evaluate_registrations(cross_client, config, mode="hourly")
    children = list(getattr(evaluate_registrations, "last_children", []) or [])
    payload = {
        "children": public_safe_structure(config, children),
        "alerts": public_safe_structure(config, alerts),
    }
    print(json.dumps(payload, indent=2))
    artifact_dir = Path(args.artifact_dir or "artifacts")
    _write_public_artifact(config, payload, artifact_dir / "parent_watch.json")
    if args.actions:
        prepared = process_prepared_submissions(
            cross_client, config, children=children, parent_alerts=alerts
        )
        _write_public_artifact(config, prepared, artifact_dir / "prepared_submissions.json")
        print(json.dumps(prepared, indent=2))
    if not args.read_only:
        deliver(
            issue_client,
            config,
            [],
            alerts,
            run_kind="parent-watch",
            write_issue=args.tracking_issue,
            email_state_path=artifact_dir / "alert_state.json",
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lemmapilot-pr-watch", description="LemmaPilot PR-Watch automation")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument("--config", default=None, help="Path to config YAML")

    sub = p.add_subparsers(dest="command", required=True)

    d = sub.add_parser("discover", help="Discover PRs, classify, readiness, alerts")
    d.add_argument("--mode", choices=["priority", "hourly", "full"], default="hourly")
    d.add_argument("--ledger", default="state/ledger.json")
    d.add_argument("--artifact-dir", default="artifacts")
    d.add_argument("--force-ledger-write", action="store_true")
    d.add_argument("--deep", action="store_true", help="Force deep enrich in priority mode")
    d.add_argument("--include-non-priority", action="store_true")
    d.add_argument("--actions", action="store_true", help="Attempt gated safe actions")
    d.add_argument("--owner-merge", action="store_true", help="Run owner-repo merge sweep (gated)")
    d.add_argument("--tracking-issue", action="store_true")
    d.add_argument("--outreach-dir", default=None)
    d.add_argument("--print-priority", action="store_true")
    d.set_defaults(func=cmd_discover)

    c = sub.add_parser("classify", help="Classify text against priority patterns")
    c.add_argument("--text", default="")
    c.add_argument("--file", default=None)
    c.set_defaults(func=cmd_classify)

    g = sub.add_parser("digest", help="Daily digest from ledger / fresh scan")
    g.add_argument("--ledger", default="state/ledger.json")
    g.add_argument("--artifact-dir", default="artifacts")
    g.add_argument("--offline", action="store_true")
    g.add_argument("--tracking-issue", action="store_true")
    g.add_argument("--owner-merge", action="store_true")
    g.add_argument("--actions", action="store_true", help="Attempt gated prepared submissions")
    g.add_argument("--outreach-dir", default=None)
    g.set_defaults(func=cmd_digest)

    w = sub.add_parser("parent-watch", help="Evaluate parent-merge registrations")
    w.add_argument("--tracking-issue", action="store_true")
    w.add_argument("--artifact-dir", default="artifacts")
    w.add_argument("--actions", action="store_true", help="Attempt gated prepared submissions")
    w.add_argument("--read-only", action="store_true", help="Skip alert delivery writes")
    w.set_defaults(func=cmd_parent_watch)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _setup_logging(args.verbose)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
