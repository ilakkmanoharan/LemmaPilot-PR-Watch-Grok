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
from .actions import apply_safe_actions_for_findings
from .classifier import sort_by_priority
from .config import load_config
from .discovery import discover
from .github_client import GitHubClient
from .ledger import content_hash, load_ledger, save_ledger, upsert_prs
from .outreach import write_drafts
from .readiness import analyze
from .watcher import evaluate_registrations

log = logging.getLogger("lemmapilot_pr_watch")


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")


def _client(config: dict[str, Any]) -> GitHubClient:
    disc = config.get("discovery") or {}
    return GitHubClient(
        respect_rate_limit=bool(disc.get("respect_rate_limit", True)),
        pause_seconds=float(disc.get("rate_limit_pause_seconds") or 2),
    )


def _write_artifact(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
        fh.write("\n")


def cmd_discover(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    client = _client(config)
    priority_only = args.mode == "priority"
    deep = args.mode != "priority" or args.deep
    # Priority watch: deep enrich only priority hits to stay cheap.
    entries = discover(client, config, priority_only=priority_only, deep=True)
    if priority_only and not args.include_non_priority:
        entries = [e for e in entries if e.get("is_priority") or e.get("is_draft")]
    entries = sort_by_priority(entries, config)

    ledger = load_ledger(args.ledger)
    ledger = upsert_prs(ledger, entries)
    findings = analyze(entries, config)
    parent_alerts = evaluate_registrations(client, config)
    ledger["findings"] = findings
    ledger["parent_watch"] = parent_alerts
    ledger["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ledger["run_kind"] = args.mode
    ledger["version"] = 1
    ledger["content_hash"] = content_hash(ledger)

    artifact_dir = Path(args.artifact_dir or "artifacts")
    _write_artifact(ledger, artifact_dir / "ledger.json")
    _write_artifact(
        {
            "priority_prs": [e for e in entries if e.get("is_priority")],
            "draft_prs": [e for e in entries if e.get("is_draft")],
            "counts": {
                "total": len(entries),
                "priority": sum(1 for e in entries if e.get("is_priority")),
                "drafts": sum(1 for e in entries if e.get("is_draft")),
                "findings": len(findings),
                "parent_alerts": len(parent_alerts),
            },
        },
        artifact_dir / "snapshot.json",
    )

    changed = save_ledger(ledger, args.ledger, only_if_changed=not args.force_ledger_write)
    log.info("ledger write=%s hash=%s entries=%s findings=%s", changed, ledger["content_hash"][:12], len(entries), len(findings))

    if args.actions:
        by_key = {(p["repo"], int(p["number"])): p for p in entries}
        action_results = apply_safe_actions_for_findings(client, config, findings, by_key)
        _write_artifact(action_results, artifact_dir / "actions.json")

    if args.outreach_dir:
        write_drafts(findings, args.outreach_dir, config)

    deliver(
        client,
        config,
        findings,
        parent_alerts,
        run_kind=args.mode,
        write_issue=args.tracking_issue,
    )

    if args.print_priority:
        print("## Priority PRs")
        for e in entries:
            if not e.get("is_priority"):
                continue
            print(
                f"- [{e.get('priority_tag')}] {e.get('repo')}#{e.get('number')} "
                f"draft={e.get('is_draft')} ci={(e.get('ci') or {}).get('state')} "
                f"{e.get('title')}"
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
    client = _client(config)
    ledger = load_ledger(args.ledger)
    findings = ledger.get("findings") or []
    parent_alerts = ledger.get("parent_watch") or []
    # Re-scan lightly for daily digest freshness
    if not args.offline:
        entries = discover(client, config, priority_only=False, deep=True)
        ledger = upsert_prs(ledger, entries)
        findings = analyze(entries, config)
        parent_alerts = evaluate_registrations(client, config)
        ledger["findings"] = findings
        ledger["parent_watch"] = parent_alerts
        ledger["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        save_ledger(ledger, args.ledger, only_if_changed=True)
        artifact_dir = Path(args.artifact_dir or "artifacts")
        _write_artifact(ledger, artifact_dir / "ledger.json")

    if args.outreach_dir:
        write_drafts(findings, args.outreach_dir, config)

    deliver(client, config, findings, parent_alerts, run_kind="daily-digest", write_issue=args.tracking_issue)
    return 0


def cmd_parent_watch(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    client = _client(config)
    alerts = evaluate_registrations(client, config)
    print(json.dumps(alerts, indent=2))
    deliver(client, config, [], alerts, run_kind="parent-watch", write_issue=args.tracking_issue)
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
    g.add_argument("--outreach-dir", default="artifacts/outreach")
    g.set_defaults(func=cmd_digest)

    w = sub.add_parser("parent-watch", help="Evaluate parent-merge registrations")
    w.add_argument("--tracking-issue", action="store_true")
    w.set_defaults(func=cmd_parent_watch)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _setup_logging(args.verbose)
    # Prefer CROSS_REPO_TOKEN for cross-repo reads when present (broader scope).
    if os.environ.get("CROSS_REPO_TOKEN") and not os.environ.get("GITHUB_TOKEN"):
        os.environ["GITHUB_TOKEN"] = os.environ["CROSS_REPO_TOKEN"]
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
