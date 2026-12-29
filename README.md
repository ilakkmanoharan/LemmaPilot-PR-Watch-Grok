# LemmaPilot-PR-Watch-Grok

Public home for **LemmaPilot-PR-Watch-Police-Automation** (Ilakkuvaselvi Manoharan, `@ilakkmanoharan`).

This repository holds the design, governing workflow copies, and the **first working automation**: priority classification (Yang–Mills / BSD / Collatz), PR discovery and ledger, parent-merge watch, readiness checks, batched alerts, dry-run safe actions, and draft-only outreach.

Related public register (read and link; do not duplicate): [LemmaPilot-PR-Watch](https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch).

## Quick start

```bash
pip install -e ".[dev]"
export GITHUB_TOKEN=ghp_...   # or CROSS_REPO_TOKEN for cross-repo reads
python -m lemmapilot_pr_watch discover --mode priority --print-priority
python -m lemmapilot_pr_watch parent-watch --read-only
pytest -q
```

Setup, secrets and how to enable Actions: **[docs/SETUP.md](docs/SETUP.md)**.

## What runs

| Workflow | Cadence | Role |
|---|---|---|
| `priority-watch.yml` | Every 5 minutes (GitHub cron minimum) | Priority PRs + draft readiness |
| `hourly-scan.yml` | Hourly | Full scan, readiness, parent-merge watch |
| `daily-digest.yml` | Daily ~08:00 CST | Digest + outreach drafts |
| `ci.yml` | Push / PR | Unit tests |

Alerts: one batch per run via Actions job summary and a single deduplicated tracking issue. Optional email uses repository secrets only. Ledger snapshots prefer **artifacts** over committing churn every run.

Safe actions (mark draft ready via GraphQL, update-branch refresh for fork heads, open prepared submissions, owner merge sweep) are **off by default**. The owner authorized the scheduled pipeline to run on **2026-12-29**; writes stay dry-run unless repository **variables** explicitly opt in. Export `CROSS_REPO_TOKEN` under that name (see SETUP). Tracking issues use `github.token`. Public exports use a fail-closed allowlist; private repo names never enter this observer's scan set.

Readiness includes a configurable accompanying-paper check for research PRs (local title/body/files only). Exact receipt identity and stronger merge/submission gates are documented in [docs/SETUP.md](docs/SETUP.md).

**Hard guardrails:** never force-push, alter mathematics, fake proofs, suppress `sorryAx`, relabel `verify`, bypass leases, duplicate an occupied target, or touch `#235868`. Outreach/X posts are drafts only.

## Package layout

```text
config/default.yaml          # patterns, repos, SLAs, action flags
src/lemmapilot_pr_watch/     # classifier, discovery, ledger, readiness, watcher, alerts, actions
tests/                       # fixtures for classifier, readiness, guardrails
.github/workflows/           # priority / hourly / daily / ci
state/                       # optional public-safe ledger snapshot
docs/SETUP.md                # secrets and enablement
```

## Design docs

| Document | Description |
|---|---|
| [DESIGN.md](DESIGN.md) | Full design in one file |
| [AGENTS.md](AGENTS.md) | Entry points for agents |
| [docs/README.md](docs/README.md) | Topic index for the split docs |
| [docs/SETUP.md](docs/SETUP.md) | Secrets, Actions, local run |
| [research/workflow/FLOWCHART.md](research/workflow/FLOWCHART.md) | Governing unified workflow v1.0 |
| [research/workflow/RULEBOOK.md](research/workflow/RULEBOOK.md) | Governing unified rulebook v1.0 |

## Public-repo constraints

- No personal email addresses, private repository names, tokens, private prompts or unreleased research in this public repository.
- Private-repo monitoring, if used, is configured via the `PRIVATE_WATCH_REPOS` secret and redacted from public logs, issues and commits.
- Outreach texts under [docs/07-outreach-drafts.md](docs/07-outreach-drafts.md) and generated `artifacts/outreach/` drafts require Ilak's approval before anything is sent.
