"""Reference monitor cannot authorize or perform owner merges."""
from __future__ import annotations

from typing import Any

from .github_client import GitHubClient


def _ci_ok(pr: dict[str, Any]) -> tuple[bool, str]:
    ci = pr.get("ci") or {}
    if not pr.get("head_sha") or ci.get("state") != "success" or ci.get("pending") or ci.get("failing"):
        return False, "Current-head CI not positively established."
    return True, "CI diagnostic only; branch, proof and review gates still required."


def eligible_for_owner_merge(client: GitHubClient, config: dict[str, Any], pr: dict[str, Any],
                             *, default_branch: str, all_prs: list[dict[str, Any]],
                             findings: list[dict[str, Any]]) -> tuple[bool, str]:
    # The old sweep lacked trusted review/security/threads, exact proof/axiom,
    # full diff/branch protection and current author gates. Never claim eligibility.
    return False, "Automatic owner merge disabled; canonical worker must verify every gate."


def run_owner_merge_sweep(client: GitHubClient, config: dict[str, Any],
                          prs: list[dict[str, Any]], findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"ok": False, "skipped": True, "reason": "Owner merge requires canonical worker; no write."}]
