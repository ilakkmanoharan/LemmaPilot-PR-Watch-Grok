# Setup — LemmaPilot PR-Watch automation

This repository is the public home for LemmaPilot PR-Watch. Workflows run on **standard GitHub-hosted runners** only (zero-cost CI plan).

## Enable Actions

1. Open **Settings → Actions → General** and allow GitHub Actions workflows.
2. Ensure **Actions permissions** can create issues (for the deduplicated tracking issue).
3. Merge (or enable on the PR branch) the workflows under `.github/workflows/`:
   - `priority-watch.yml` — every **5 minutes** (GitHub cron minimum; platform limitation)
   - `hourly-scan.yml` — hourly full scan + parent-merge watch
   - `daily-digest.yml` — daily digest (~08:00 America/Chicago / 14:00 UTC CST anchor)
   - `ci.yml` — unit tests on push/PR

Scheduled workflows only run on the default branch after merge.

## Required and optional secrets

| Secret | Required? | Purpose |
|---|---|---|
| `GITHUB_TOKEN` | Automatic | Read this repo; write tracking issues when `issues: write` is granted. **Cannot** write to other repositories. |
| `CROSS_REPO_TOKEN` | Recommended | Fine-grained or classic PAT (or GitHub App token) with `pull_requests: read` (and `write` only if enabling safe actions) on `lefttosolve2/open-math-agents` and other watched public repos. Used instead of `GITHUB_TOKEN` for cross-repo discovery when set. |
| `PRIVATE_WATCH_REPOS` | Optional | Comma-separated private repo slugs for monitoring. **Never** commit these names; the automation redacts them from public logs, issues and commits. |
| `ALERT_EMAIL_TO` | Optional | Alert recipient. Configured only via secrets — not stored in public config. |
| `ALERT_SMTP_HOST` | Optional | SMTP host for the email channel. |
| `ALERT_SMTP_PORT` | Optional | SMTP port (default 587). |
| `ALERT_SMTP_USER` | Optional | SMTP username. |
| `ALERT_SMTP_PASSWORD` | Optional | SMTP password. |
| `ALERT_EMAIL_FROM` | Optional | From address (defaults to SMTP user). |

### Why `CROSS_REPO_TOKEN`?

The default Actions `GITHUB_TOKEN` is scoped to **this** repository. Discovery of PRs on `lefttosolve2/open-math-agents` and other upstreams needs a token that can read those repos. Opening prepared upstream submissions (when explicitly enabled) also requires write scope on the target — never rely on `GITHUB_TOKEN` for that.

Suggested fine-grained PAT scopes:

- Read access to public upstreams and owner forks listed in `config/default.yaml`
- Contents: read; Pull requests: read (add write only when enabling actions)
- Metadata: read

## Enabling safe actions (off by default)

All writes are **dry-run** unless you opt in:

| Environment / config | Effect |
|---|---|
| `actions.dry_run: true` (default) | No writes |
| `LEMMAPILOT_DRY_RUN=false` | Allow writes when action flags are on |
| `LEMMAPILOT_MARK_DRAFT_READY=true` | Mark ready drafts non-draft |
| `LEMMAPILOT_REFRESH_STALE=true` | Merge upstream `main` into stale heads (merge commit only) |
| `LEMMAPILOT_OPEN_SUBMISSION=true` | Hook for prepared upstream submission (needs `CROSS_REPO_TOKEN`) |

**Never enabled by this automation:** force-push, altering mathematics, faking proofs, suppressing `sorryAx`, relabeling `verify`, bypassing leases, duplicating an occupied target, or touching protected PR `#235868`.

## Local run

```bash
pip install -e ".[dev]"
export GITHUB_TOKEN=...          # or CROSS_REPO_TOKEN
python -m lemmapilot_pr_watch discover --mode priority --print-priority
pytest -q
```

Ledger output defaults to `artifacts/` (upload as a workflow artifact). Committing `state/ledger.json` on every run is avoided; use `--force-ledger-write` only when intentionally persisting a public-safe snapshot.

## Public-repo constraints

- No personal email addresses, private repository names, tokens, or private research in commits, issues, or logs.
- Outreach and X posts are **drafts only** (`artifacts/outreach/`); never sent automatically.
- Related public register (read/link, do not duplicate): [LemmaPilot-PR-Watch](https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch).
