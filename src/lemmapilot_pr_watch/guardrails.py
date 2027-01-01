"""Hard guardrails: never force-push, alter math, fake proofs, etc."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


FORBIDDEN_ACTIONS = frozenset(
    {
        "force_push",
        "alter_mathematics",
        "fake_proof",
        "suppress_sorryAx",
        "relabel_verify",
        "bypass_lease",
        "duplicate_occupied_target",
        "touch_protected_pr",
    }
)


# These policy decisions belong to the single central hourly worker, never
# this observer. Repository variables cannot turn this observer into a writer.
CENTRAL_WORKER_ACTIONS = frozenset({
    "mark_draft_ready", "refresh_stale_branch", "open_prepared_submission",
    "owner_merge_sweep",
})


@dataclass(frozen=True)
class GuardrailResult:
    allowed: bool
    reason: str
    action: str


def is_protected(config: dict[str, Any], repo: str, number: int) -> bool:
    for item in config.get("protected_prs") or []:
        if item.get("repo") == repo and int(item.get("number") or 0) == int(number):
            return True
    return False


def check_action(
    action: str,
    config: dict[str, Any],
    *,
    repo: str | None = None,
    number: int | None = None,
    force: bool = False,
    alters_math: bool = False,
    fakes_proof: bool = False,
    suppresses_sorry: bool = False,
    relabels_verify: bool = False,
    bypasses_lease: bool = False,
    duplicates_target: bool = False,
) -> GuardrailResult:
    """Return whether a proposed write action is allowed."""
    if action in FORBIDDEN_ACTIONS or force or alters_math or fakes_proof:
        return GuardrailResult(False, "Forbidden action class under LemmaPilot guardrails.", action)
    if suppresses_sorry:
        return GuardrailResult(False, "Never suppress sorryAx.", action)
    if relabels_verify:
        return GuardrailResult(False, "Never relabel verify.", action)
    if bypasses_lease:
        return GuardrailResult(False, "Never bypass leases.", action)
    if duplicates_target:
        return GuardrailResult(False, "Never duplicate an occupied target.", action)
    if repo is not None and number is not None and is_protected(config, repo, number):
        return GuardrailResult(False, "Protected PR must be left alone.", action)

    if action in CENTRAL_WORKER_ACTIONS:
        return GuardrailResult(False, "Central hourly worker owns this action; observer is read-only.", action)

    actions_cfg = config.get("actions") or {}
    if actions_cfg.get("dry_run", True):
        return GuardrailResult(False, "dry_run=true; action not executed (safe default).", action)

    flag_map = {
        "mark_draft_ready": "mark_draft_ready",
        "refresh_stale_branch": "refresh_stale_branch",
        "open_prepared_submission": "open_prepared_submission",
        "owner_merge_sweep": "owner_merge_sweep",
    }
    required = flag_map.get(action)
    if required and not actions_cfg.get(required):
        return GuardrailResult(
            False,
            f"Action {action} disabled in config (explicit opt-in required).",
            action,
        )

    return GuardrailResult(True, "allowed", action)
