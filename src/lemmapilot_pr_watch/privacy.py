"""Public-safe redaction for private repository monitoring."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import Any

PRIVATE_PLACEHOLDER = "<private-repo>"
PRIVATE_URL_PLACEHOLDER = "https://github.com/<private-repo>"
PRIVATE_TITLE_PLACEHOLDER = "<private-pr-title>"


def private_repos(config: dict[str, Any]) -> list[str]:
    return list(config.get("_private_watch_repos") or [])


def is_private_repo(config: dict[str, Any], repo: str | None) -> bool:
    if not repo:
        return False
    return repo in set(private_repos(config))


def redact_repo(config: dict[str, Any], repo: str | None) -> str:
    if not repo:
        return ""
    return PRIVATE_PLACEHOLDER if is_private_repo(config, repo) else repo


def _repo_patterns(repo: str) -> list[re.Pattern[str]]:
    owner, _, name = repo.partition("/")
    escaped = re.escape(repo)
    return [
        re.compile(escaped, re.I),
        re.compile(rf"github\.com/{re.escape(owner)}/{re.escape(name)}(?:/[^\\s)\\]]*)?", re.I),
        re.compile(rf"api\.github\.com/repos/{re.escape(owner)}/{re.escape(name)}(?:/[^\\s)\\]]*)?", re.I),
    ]


def redact_text(config: dict[str, Any], text: str | None) -> str:
    """Remove private repo names and their GitHub URLs from arbitrary text."""
    if not text:
        return ""
    out = str(text)
    for repo in private_repos(config):
        for pat in _repo_patterns(repo):
            out = pat.sub(
                PRIVATE_URL_PLACEHOLDER if "github.com" in pat.pattern else PRIVATE_PLACEHOLDER,
                out,
            )
        # Bare owner/name already handled; also scrub "owner/name#123"
        out = re.sub(
            rf"{re.escape(repo)}#\d+",
            f"{PRIVATE_PLACEHOLDER}#0",
            out,
            flags=re.I,
        )
    return out


def public_url(config: dict[str, Any], repo: str | None, number: int | None = None, url: str | None = None) -> str:
    if is_private_repo(config, repo):
        return PRIVATE_URL_PLACEHOLDER
    if url:
        return redact_text(config, url)
    if repo and number:
        return f"https://github.com/{repo}/pull/{number}"
    return ""


def public_safe_pr(config: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """Return a copy safe for logs, issues, artifacts and outreach."""
    out = deepcopy(entry)
    repo = out.get("repo")
    private = bool(out.get("private")) or is_private_repo(config, repo)
    out["private"] = private
    if private:
        out["repo"] = PRIVATE_PLACEHOLDER
        out["url"] = PRIVATE_URL_PLACEHOLDER
        out["title"] = PRIVATE_TITLE_PLACEHOLDER
        out["body"] = ""
        out["head_ref"] = "<redacted>"
        out["head_sha"] = (out.get("head_sha") or "")[:8] + "…" if out.get("head_sha") else ""
        out["files"] = ["<redacted>"] if out.get("files") else []
        out["priority_patterns"] = []
    else:
        out["repo"] = redact_repo(config, repo)
        out["url"] = public_url(config, repo, out.get("number"), out.get("url"))
        out["title"] = redact_text(config, out.get("title"))
        out["body"] = redact_text(config, (out.get("body") or "")[:2000])
    return out


def public_safe_finding(config: dict[str, Any], finding: dict[str, Any]) -> dict[str, Any]:
    out = deepcopy(finding)
    repo = out.get("repo")
    if is_private_repo(config, repo):
        out["repo"] = PRIVATE_PLACEHOLDER
        out["url"] = PRIVATE_URL_PLACEHOLDER
        out["title"] = PRIVATE_TITLE_PLACEHOLDER
        out["blocker"] = redact_text(config, out.get("blocker"))
        out["next_action"] = redact_text(config, out.get("next_action"))
    else:
        out["repo"] = redact_repo(config, repo)
        out["url"] = public_url(config, repo, out.get("number"), out.get("url"))
        out["title"] = redact_text(config, out.get("title"))
        out["blocker"] = redact_text(config, out.get("blocker"))
        out["next_action"] = redact_text(config, out.get("next_action"))
    return out


def public_safe_structure(config: dict[str, Any], data: Any) -> Any:
    """Recursively redact strings and known PR-shaped dicts for public artifacts."""
    if isinstance(data, dict):
        if "repo" in data and ("number" in data or "is_draft" in data or "priority_tag" in data):
            # PR-like
            if data.get("blocker") or data.get("next_action") or data.get("kind"):
                return public_safe_finding(config, data)
            return public_safe_pr(config, data)
        return {k: public_safe_structure(config, v) for k, v in data.items()}
    if isinstance(data, list):
        return [public_safe_structure(config, v) for v in data]
    if isinstance(data, str):
        return redact_text(config, data)
    return data


def contains_private_leak(config: dict[str, Any], text: str) -> list[str]:
    """Return list of leaked private repo identifiers found in text."""
    leaks: list[str] = []
    blob = text or ""
    for repo in private_repos(config):
        if repo.lower() in blob.lower():
            leaks.append(repo)
            continue
        owner, _, name = repo.partition("/")
        if owner and name and f"github.com/{owner}/{name}".lower() in blob.lower():
            leaks.append(repo)
    return leaks


def assert_no_private_leak(config: dict[str, Any], payload: Any, *, context: str = "") -> None:
    """Raise AssertionError if private repo name/URL/title material appears."""
    if isinstance(payload, (dict, list)):
        blob = json.dumps(payload, sort_keys=True)
    else:
        blob = str(payload)
    leaks = contains_private_leak(config, blob)
    if leaks:
        raise AssertionError(f"Private repo leak in {context or 'payload'}: {leaks}")
