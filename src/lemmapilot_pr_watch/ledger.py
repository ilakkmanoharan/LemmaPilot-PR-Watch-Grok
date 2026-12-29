"""Public-safe ledger persistence (JSON). Prefer artifacts over git churn."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def ledger_path(root: str | Path | None = None) -> Path:
    base = Path(root) if root else Path(__file__).resolve().parents[2]
    return base / "state" / "ledger.json"


def load_ledger(path: str | Path | None = None) -> dict[str, Any]:
    p = Path(path) if path else ledger_path()
    if not p.is_file():
        return {"version": 1, "prs": [], "findings": [], "parent_watch": [], "updated_at": None}
    with p.open(encoding="utf-8") as fh:
        return json.load(fh)


def content_hash(ledger: dict[str, Any]) -> str:
    """Stable hash ignoring scanned_at / updated_at churn for change detection."""
    clone = {
        "prs": [
            {k: v for k, v in pr.items() if k not in {"scanned_at", "body"}}
            for pr in sorted(ledger.get("prs") or [], key=lambda x: (x.get("repo"), x.get("number")))
        ],
        "findings": ledger.get("findings") or [],
        "parent_watch": ledger.get("parent_watch") or [],
    }
    blob = json.dumps(clone, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


def save_ledger(
    ledger: dict[str, Any],
    path: str | Path | None = None,
    *,
    only_if_changed: bool = True,
) -> bool:
    """Write ledger. Returns True if a write occurred."""
    p = Path(path) if path else ledger_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    if only_if_changed and p.is_file():
        previous = load_ledger(p)
        if content_hash(previous) == content_hash(ledger):
            return False
    with p.open("w", encoding="utf-8") as fh:
        json.dump(ledger, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return True


def upsert_prs(ledger: dict[str, Any], entries: list[dict[str, Any]]) -> dict[str, Any]:
    by_key = {(pr.get("repo"), pr.get("number")): pr for pr in ledger.get("prs") or []}
    for entry in entries:
        by_key[(entry.get("repo"), entry.get("number"))] = entry
    ledger["prs"] = sorted(by_key.values(), key=lambda x: (x.get("repo") or "", x.get("number") or 0))
    return ledger


def pr_key(repo: str, number: int) -> str:
    return f"{repo}#{number}"
