"""Priority classifier: yang-mills | bsd | collatz | other."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable


PRIORITY_TAGS = ("yang-mills", "bsd", "collatz", "other")


@dataclass(frozen=True)
class Classification:
    tag: str
    matched_patterns: list[str] = field(default_factory=list)
    score_text: str = ""

    @property
    def is_priority(self) -> bool:
        return self.tag in {"yang-mills", "bsd", "collatz"}


def _compile_patterns(config: dict[str, Any]) -> dict[str, list[re.Pattern[str]]]:
    compiled: dict[str, list[re.Pattern[str]]] = {}
    for tag, patterns in (config.get("priority_patterns") or {}).items():
        compiled[tag] = [re.compile(p) for p in patterns]
    return compiled


def classify_text(text: str, config: dict[str, Any]) -> Classification:
    """Tag a PR/target from title, body, paths and labels using configurable patterns."""
    compiled = _compile_patterns(config)
    order = config.get("priority_order") or list(PRIORITY_TAGS)
    matches: dict[str, list[str]] = {}

    for tag, patterns in compiled.items():
        hit: list[str] = []
        for pat in patterns:
            if pat.search(text or ""):
                hit.append(pat.pattern)
        if hit:
            matches[tag] = hit

    for tag in order:
        if tag == "other":
            continue
        if tag in matches:
            return Classification(tag=tag, matched_patterns=matches[tag], score_text=text[:500])

    return Classification(tag="other", matched_patterns=[], score_text=(text or "")[:500])


def classify_pr(pr: dict[str, Any], config: dict[str, Any]) -> Classification:
    """Classify a PR dict (GitHub API shape or ledger shape)."""
    parts: list[str] = [
        str(pr.get("title") or ""),
        str(pr.get("body") or ""),
        str(pr.get("head_ref") or pr.get("head", {}).get("ref") or ""),
        str(pr.get("base_ref") or pr.get("base", {}).get("ref") or ""),
    ]
    files = pr.get("files") or pr.get("filenames") or []
    if isinstance(files, list):
        parts.extend(str(f) for f in files)
    labels = pr.get("labels") or []
    for lab in labels:
        if isinstance(lab, dict):
            parts.append(str(lab.get("name") or ""))
        else:
            parts.append(str(lab))
    return classify_text("\n".join(parts), config)


def priority_sort_key(tag: str, config: dict[str, Any]) -> int:
    order = config.get("priority_order") or list(PRIORITY_TAGS)
    try:
        return order.index(tag)
    except ValueError:
        return len(order)


def sort_by_priority(items: Iterable[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    """Stable sort: priority tags first, then number ascending."""
    return sorted(
        items,
        key=lambda it: (
            priority_sort_key(it.get("priority_tag") or "other", config),
            it.get("repo") or "",
            it.get("number") or 0,
        ),
    )
