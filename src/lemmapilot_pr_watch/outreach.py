"""Maintainer and X outreach — drafts only, never sent automatically."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .privacy import public_safe_structure


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def draft_maintainer_message(findings: list[dict[str, Any]]) -> str:
    priority = [f for f in findings if f.get("priority_tag") in {"yang-mills", "bsd", "collatz"}]
    lines = [
        "Subject: LemmaPilot PR-Watch — lineage / blockers (DRAFT — not sent)",
        "",
        "Dear maintainers,",
        "",
        "This message was generated as a draft by LemmaPilot PR-Watch. It has NOT been sent.",
        "Owner approval is required before any outreach.",
        "",
        "Priority items:",
    ]
    if not priority:
        lines.append("- (none in this batch)")
    for f in priority[:20]:
        lines.append(
            f"- [{f.get('severity')}] {f.get('repo')}#{f.get('number')} "
            f"({f.get('priority_tag')}): {f.get('blocker')}"
        )
        lines.append(f"  Next: {f.get('next_action')}")
    lines.extend(
        [
            "",
            "Public register: https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch",
            "Watch home: https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch-Grok",
            "",
            "Best,",
            "Ilakkuvaselvi Manoharan (@ilakkmanoharan)",
            f"Draft generated at {_stamp()}",
        ]
    )
    return "\n".join(lines)


def draft_x_post(findings: list[dict[str, Any]]) -> str:
    ym = [f for f in findings if f.get("priority_tag") == "yang-mills"]
    bsd = [f for f in findings if f.get("priority_tag") == "bsd"]
    col = [f for f in findings if f.get("priority_tag") == "collatz"]
    bits = []
    if ym:
        bits.append(f"Yang–Mills:{len(ym)}")
    if bsd:
        bits.append(f"BSD:{len(bsd)}")
    if col:
        bits.append(f"Collatz:{len(col)}")
    summary = ", ".join(bits) or "routine watch"
    return (
        "DRAFT — not posted\n"
        f"LemmaPilot PR-Watch update ({summary}). "
        "Lineage/credit and open blockers tracked at "
        "https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch "
        f"(generated {_stamp()})."
    )


def write_drafts(
    findings: list[dict[str, Any]],
    out_dir: str | Path,
    config: dict[str, Any] | None = None,
) -> dict[str, Path]:
    """Write outreach drafts to disk. Never sends."""
    config = config or {}
    if (config.get("outreach") or {}).get("auto_send"):
        raise RuntimeError("outreach.auto_send must remain false; refusing to send.")

    path = Path(out_dir)
    path.mkdir(parents=True, exist_ok=True)
    maint = path / "maintainer-message.draft.txt"
    xpost = path / "x-post.draft.txt"
    safe = public_safe_structure(config, findings)
    maint.write_text(draft_maintainer_message(safe), encoding="utf-8")
    xpost.write_text(draft_x_post(safe), encoding="utf-8")
    return {"maintainer": maint, "x_post": xpost}
