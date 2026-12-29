"""Load and validate public-safe configuration."""

from __future__ import annotations

import json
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


def _env_bool(name: str) -> bool | None:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return None
    if raw.lower() in {"1", "true", "yes", "on"}:
        return True
    if raw.lower() in {"0", "false", "no", "off"}:
        return False
    return None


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

    # Action overrides from repository variables / env (explicit opt-in; default dry-run).
    actions = config.setdefault("actions", {})
    dry = _env_bool("LEMMAPILOT_DRY_RUN")
    if dry is not None:
        actions["dry_run"] = dry
    for env_name, key in (
        ("LEMMAPILOT_MARK_DRAFT_READY", "mark_draft_ready"),
        ("LEMMAPILOT_REFRESH_STALE", "refresh_stale_branch"),
        ("LEMMAPILOT_OPEN_SUBMISSION", "open_prepared_submission"),
        ("LEMMAPILOT_OWNER_MERGE_SWEEP", "owner_merge_sweep"),
    ):
        val = _env_bool(env_name)
        if val is not None:
            actions[key] = val

    alerts = config.setdefault("alerts", {})
    # Enable email automatically when the required secrets exist.
    if os.environ.get("ALERT_EMAIL_TO") and os.environ.get("ALERT_SMTP_HOST") and os.environ.get("ALERT_SMTP_USER"):
        alerts["email_enabled"] = True
        alerts["email_to_configured"] = True  # never store the address itself

    config["prepared_submissions"] = load_prepared_submissions(config)
    return config


def load_prepared_submissions(config: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """
    Explicit pre-approved prepared submissions from YAML plus optional
    LEMMAPILOT_PREPARED_SUBMISSIONS JSON (repository variable or secret).
    """
    items: list[dict[str, Any]] = []
    raw_cfg = (config or {}).get("prepared_submissions") or []
    if isinstance(raw_cfg, list):
        items.extend([x for x in raw_cfg if isinstance(x, dict)])
    env_raw = os.environ.get("LEMMAPILOT_PREPARED_SUBMISSIONS", "").strip()
    if env_raw:
        try:
            parsed = json.loads(env_raw)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            parsed = parsed.get("submissions") or parsed.get("prepared_submissions") or []
        if isinstance(parsed, list):
            items.extend([x for x in parsed if isinstance(x, dict)])
    # Deduplicate by upstream+target+head
    seen: set[tuple[str, str, str]] = set()
    out: list[dict[str, Any]] = []
    for item in items:
        key = (
            str(item.get("upstream") or item.get("upstream_repo") or ""),
            str(item.get("target") or ""),
            str(item.get("head") or ""),
        )
        if not key[0] or not key[1] or not key[2] or key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def public_repo_list(config: dict[str, Any]) -> list[str]:
    """Return only public/configured repos safe to name in logs."""
    repos: list[str] = []
    for item in config.get("upstreams", []):
        if isinstance(item, dict) and item.get("repo"):
            repos.append(item["repo"])
    repos.extend(config.get("owner_repos", []))
    seen: set[str] = set()
    out: list[str] = []
    for r in repos:
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


def all_watch_repos(config: dict[str, Any]) -> list[str]:
    """Public observer scan set only. Private names stay out of this process."""
    return [r for r in public_repo_list(config) if not is_private_repo(config, r)]


def is_private_repo(config: dict[str, Any], repo: str) -> bool:
    from .privacy import is_private_repo as _is

    return _is(config, repo)


def redact_repo(config: dict[str, Any], repo: str) -> str:
    from .privacy import redact_repo as _redact

    return _redact(config, repo)


def fork_repos(config: dict[str, Any]) -> set[str]:
    """Owner forks of upstream projects — never merge-sweep these as owner repos."""
    forks: set[str] = set()
    owner = config.get("owner_login") or "ilakkmanoharan"
    for u in config.get("upstreams", []) or []:
        if not isinstance(u, dict) or not u.get("repo"):
            continue
        _, _, name = u["repo"].partition("/")
        forks.add(f"{owner}/{name}")
    # Explicit known forks from owner_repos naming
    for r in config.get("owner_repos") or []:
        if r.endswith(
            (
                "/open-math-agents",
                "/mathlib4",
                "/formal-conjectures",
                "/formal-papers-2026",
                "/cslib-frontier",
                "/TauCetiRoadmap",
            )
        ):
            forks.add(r)
    return forks


def non_fork_owner_repos(config: dict[str, Any]) -> list[str]:
    forks = fork_repos(config)
    return [r for r in (config.get("owner_repos") or []) if r not in forks]


def cross_repo_token() -> str | None:
    """Token for reading/writing other repositories (secret name CROSS_REPO_TOKEN)."""
    return (
        os.environ.get("CROSS_REPO_TOKEN")
        or os.environ.get("LEMMAPILOT_CROSS_REPO_TOKEN")
        or None
    )


def local_repo_token() -> str | None:
    """Token for this watch repository (issues). Prefer github.token / GITHUB_TOKEN."""
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or cross_repo_token()
