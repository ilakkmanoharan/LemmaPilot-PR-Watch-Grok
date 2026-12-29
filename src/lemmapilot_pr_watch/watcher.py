"""Fast parent-merge watcher: flag prepared children lacking official receipts."""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import urlparse

import requests

from .github_client import GitHubClient

log = logging.getLogger(__name__)

PR_REF = re.compile(r"^(?P<repo>[^/#]+/[^/#]+)#(?P<num>\d+)$")


@dataclass
class ParentWatchAlert:
    parent_ref: str
    parent_merged: bool
    child_target: str
    prepared: bool
    has_receipt: bool
    receipt: str | None
    blocker: str
    next_action: str
    severity: str = "P0"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_pr_ref(ref: str) -> tuple[str, int] | None:
    m = PR_REF.match(ref.strip())
    if not m:
        return None
    return m.group("repo"), int(m.group("num"))


def live_site_receipt_ok(url: str, *, timeout: float = 20.0) -> bool:
    """Accept live site receipts (HTTP 200) as official delivery."""
    if not url:
        return False
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    try:
        resp = requests.get(url, timeout=timeout, allow_redirects=True)
        return resp.status_code == 200
    except requests.RequestException as exc:
        log.debug("site receipt check failed for %s: %s", url, exc)
        return False


def pr_receipt_exists(client: GitHubClient, receipt: str) -> bool:
    """Treat a PR URL or owner/repo#n as a receipt when the PR exists (any state)."""
    if not receipt:
        return False
    m = re.search(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)", receipt)
    if m:
        data = client.get_pull(m.group(1), m.group(2), int(m.group(3)))
        return data is not None
    parsed = parse_pr_ref(receipt)
    if parsed:
        owner, name = parsed[0].split("/", 1)
        return client.get_pull(owner, name, parsed[1]) is not None
    return False


def has_official_receipt(client: GitHubClient, receipt: str | None) -> bool:
    if not receipt:
        return False
    if "lefttosolve.com" in receipt or receipt.startswith("http"):
        if live_site_receipt_ok(receipt):
            return True
        if "github.com" in receipt:
            return pr_receipt_exists(client, receipt)
        return False
    return pr_receipt_exists(client, receipt)


def parent_is_merged(client: GitHubClient, parent_ref: str) -> bool:
    parsed = parse_pr_ref(parent_ref)
    if not parsed:
        return False
    repo, number = parsed
    owner, name = repo.split("/", 1)
    data = client.get_pull(owner, name, number)
    if not data:
        return False
    return bool(data.get("merged"))


def evaluate_registrations(
    client: GitHubClient,
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """
    When a registered parent merges upstream, flag prepared children with no receipt.
    Accepts live site receipts as well as PRs.
    """
    alerts: list[ParentWatchAlert] = []
    for reg in config.get("parent_watch", {}).get("registrations") or []:
        parent_ref = reg.get("parent_pr") or ""
        child_target = reg.get("child_target") or ""
        prepared = bool(reg.get("prepared"))
        receipt = reg.get("receipt")
        merged = parent_is_merged(client, parent_ref) if parent_ref else False
        got_receipt = has_official_receipt(client, receipt)

        if not merged:
            continue
        if not prepared:
            alerts.append(
                ParentWatchAlert(
                    parent_ref=parent_ref,
                    parent_merged=True,
                    child_target=child_target,
                    prepared=False,
                    has_receipt=got_receipt,
                    receipt=receipt,
                    blocker="Parent merged but child was not marked prepared.",
                    next_action="Prepare child branch, recheck, then submit if target free.",
                )
            )
            continue
        if got_receipt:
            continue
        alerts.append(
            ParentWatchAlert(
                parent_ref=parent_ref,
                parent_merged=True,
                child_target=child_target,
                prepared=True,
                has_receipt=False,
                receipt=receipt,
                blocker=(
                    f"Parent {parent_ref} merged; prepared child target "
                    f"{child_target} has no official submission receipt."
                ),
                next_action=(
                    "Submit prepared child now if lease/target free; "
                    "never duplicate an occupied target. Record site receipt or PR URL."
                ),
            )
        )
    return [a.to_dict() for a in alerts]
