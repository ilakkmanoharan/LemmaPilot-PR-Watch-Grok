"""Load and validate public-safe configuration."""

from __future__ import annotations

import os
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "default.yaml"


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(base)
    for key, value in overlay.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = deepcopy(value)
    return out


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load YAML config, optionally overlaying CONFIG_PATH env and private secret lists."""
    cfg_path = Path(path or os.environ.get("LEMMAPILOT_CONFIG", DEFAULT_CONFIG_PATH))
    with cfg_path.open(encoding="utf-8") as fh:
        config = yaml.safe_load(fh) or {}

    overlay_path = os.environ.get("LEMMAPILOT_CONFIG_OVERLAY")
    if overlay_path and Path(overlay_path).is_file():
        with Path(overlay_path).open(encoding="utf-8") as fh:
            overlay = yaml.safe_load(fh) or {}
        config = _deep_merge(config, overlay)

    # Private watch repos arrive only via secret; never write their names into public artifacts.
    private_raw = os.environ.get("PRIVATE_WATCH_REPOS", "").strip()
    if private_raw and config.get("discovery", {}).get("private_repos_from_secret", True):
        private_repos = [r.strip() for r in private_raw.split(",") if r.strip()]
        config["_private_watch_repos"] = private_repos
    else:
        config["_private_watch_repos"] = []

    # Action overrides from environment (explicit opt-in).
    actions = config.setdefault("actions", {})
    if os.environ.get("LEMMAPILOT_DRY_RUN", "").lower() in {"0", "false", "no"}:
        actions["dry_run"] = False
    if os.environ.get("LEMMAPILOT_MARK_DRAFT_READY", "").lower() in {"1", "true", "yes"}:
        actions["mark_draft_ready"] = True
    if os.environ.get("LEMMAPILOT_REFRESH_STALE", "").lower() in {"1", "true", "yes"}:
        actions["refresh_stale_branch"] = True
    if os.environ.get("LEMMAPILOT_OPEN_SUBMISSION", "").lower() in {"1", "true", "yes"}:
        actions["open_prepared_submission"] = True

    alerts = config.setdefault("alerts", {})
    if os.environ.get("ALERT_EMAIL_TO"):
        alerts["email_enabled"] = True
        alerts["email_to_configured"] = True  # never store the address itself in public fields

    return config


def public_repo_list(config: dict[str, Any]) -> list[str]:
    """Return only public/configured repos safe to name in logs."""
    repos: list[str] = []
    for item in config.get("upstreams", []):
        if isinstance(item, dict) and item.get("repo"):
            repos.append(item["repo"])
    repos.extend(config.get("owner_repos", []))
    # Deduplicate preserving order
    seen: set[str] = set()
    out: list[str] = []
    for r in repos:
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


def all_watch_repos(config: dict[str, Any]) -> list[str]:
    """Public repos plus private ones from secrets (for scanning only)."""
    return public_repo_list(config) + list(config.get("_private_watch_repos") or [])


def is_private_repo(config: dict[str, Any], repo: str) -> bool:
    return repo in set(config.get("_private_watch_repos") or [])


def redact_repo(config: dict[str, Any], repo: str) -> str:
    """Replace private repo names before writing to public logs/issues/commits."""
    if is_private_repo(config, repo):
        return "<private-repo>"
    return repo
