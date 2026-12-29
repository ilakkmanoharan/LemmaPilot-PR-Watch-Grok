# Agent entry points

This repository is the public home for LemmaPilot-PR-Watch-Police-Automation: design, governing workflow copies, and the PR-Watch automation under `src/lemmapilot_pr_watch/`.

Do **not** send outreach or X posts automatically. Do **not** write private repository names, personal emails, tokens or private research into public logs, issues or commits. Do **not** force-push, alter mathematics, fake proofs, suppress `sorryAx`, relabel `verify`, bypass leases, duplicate occupied targets, or touch protected PR `#235868`.

## Owner authorization (2026-12-29)

The owner authorized the scheduled PR-Watch pipeline to run in this public repository on **2026-12-29**. Write actions remain **off by default** (`actions.dry_run: true` and per-action flags false). Historical variable-based opt-in has been superseded by the single-writer boundary below. Upstream prepared submission and owner merge belong to the central hourly worker.

## Single-writer boundary (2026-12-29)

Scheduled public observation is authorized. Cross-repository mutation (including
prepared official delivery, refresh, draft readiness and merge sweep) is hard
disabled here, regardless of repository variables. Only the existing central
hourly worker can apply the owner-approved gates and official submission method.
Private prepared-submission metadata is not loaded into public workflow output.
The local deduplicated tracking issue remains governed by its separately scoped
repository token. No upstream or owner-repository write authorization follows
from a dry-run report.

## Read first

1. [`DESIGN.md`](DESIGN.md) — full design, workflow, specifications, compliance, incidents and drafts
2. [`research/workflow/FLOWCHART.md`](research/workflow/FLOWCHART.md) — governing unified workflow v1.0 flowchart (copied unmodified; see [`research/workflow/SOURCE.md`](research/workflow/SOURCE.md))
3. [`research/workflow/RULEBOOK.md`](research/workflow/RULEBOOK.md) — governing unified rulebook v1.0 (copied unmodified)
4. [`docs/SETUP.md`](docs/SETUP.md) — secrets, Actions enablement, dry-run defaults
5. [`config/default.yaml`](config/default.yaml) — priority patterns, repos, SLAs, action flags

## Automation commands

```bash
pip install -e ".[dev]"
python -m lemmapilot_pr_watch discover --mode priority --print-priority
python -m lemmapilot_pr_watch discover --mode hourly
python -m lemmapilot_pr_watch digest
python -m lemmapilot_pr_watch parent-watch
pytest -q
```

## Browse by topic

See [`docs/README.md`](docs/README.md) for the split documentation index.

## Related public register

[`ilakkmanoharan/LemmaPilot-PR-Watch`](https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch) is an existing related public register. Read and link to it; do not duplicate its registers here.
