# Setup — LemmaPilot PR-Watch automation

This repository is the public home for LemmaPilot PR-Watch. Workflows run on **standard GitHub-hosted runners** only (zero-cost CI plan).

## Enable Actions

1. Open **Settings → Actions → General** and allow GitHub Actions workflows.
2. Ensure **Actions permissions** can create issues (for the deduplicated tracking issue).
3. Merge the workflows under `.github/workflows/`:
   - `priority-watch.yml` — every **5 minutes** (GitHub cron minimum; platform limitation). Scans only the priority upstream (`lefttosolve2/open-math-agents`) to stay within API rate limits.
   - `hourly-scan.yml` — hourly full scan + parent-merge watch + optional owner merge sweep
   - `daily-digest.yml` — daily digest (~08:00 America/Chicago / 14:00 UTC CST anchor)
   - `ci.yml` — unit tests on push/PR

Scheduled workflows only run on the default branch after merge. Live watch workflows do **not** run on branch pushes (CI tests still do).

Concurrency groups use `cancel-in-progress: false` so an in-progress run is not cancelled mid-write.

## Required and optional secrets

| Secret | Required? | Purpose |
|---|---|---|
| `GITHUB_TOKEN` | Automatic (`github.token`) | Write the tracking issue **in this repo**. Workflows set `GITHUB_TOKEN: ${{ github.token }}` separately from the cross-repo token. |
| `CROSS_REPO_TOKEN` | Recommended | Fine-grained PAT (or GitHub App installation token) exported as env `CROSS_REPO_TOKEN`. Used for discovery and write actions on other repositories. **Must keep this name** — do not only remap it onto `GITHUB_TOKEN`, or cross-repo checks that look for `CROSS_REPO_TOKEN` will fail. |
| `PRIVATE_WATCH_REPOS` | Optional | Comma-separated private repo slugs for monitoring. **Never** commit these names. The automation redacts names, PR URLs and titles from logs, job summaries, tracking issues, artifacts and outreach. |
| `ALERT_EMAIL_TO` | Optional | Alert recipient (secret only). |
| `ALERT_SMTP_HOST` / `ALERT_SMTP_PORT` / `ALERT_SMTP_USER` / `ALERT_SMTP_PASSWORD` / `ALERT_EMAIL_FROM` | Optional | SMTP channel. Email enables automatically when `ALERT_EMAIL_TO` + host + user are present. |

### Why `CROSS_REPO_TOKEN`?

Default Actions `github.token` is scoped to **this** repository. Discovery and actions on `lefttosolve2/open-math-agents` need a token that can read (and optionally write) those repos. Suggested fine-grained scopes: Pull requests read (write only if enabling actions); Contents read; Metadata read.

## Repository variables (enable actions without code changes)

All writes default to **dry-run**. Set repository **Variables** (Settings → Secrets and variables → Actions → Variables):

| Variable | Default | Effect |
|---|---|---|
| `LEMMAPILOT_DRY_RUN` | `true` | When `false`, allow enabled write actions |
| `LEMMAPILOT_MARK_DRAFT_READY` | `false` | Mark ready drafts non-draft (GraphQL `markPullRequestReadyForReview`, verified) |
| `LEMMAPILOT_REFRESH_STALE` | `false` | Refresh stale/behind PRs via update-branch (fork heads supported); skips `[batch]` PRs; one refresh per head; not for bare CI failures |
| `LEMMAPILOT_OPEN_SUBMISSION` | `false` | Open a prepared upstream PR after occupancy check (requires `CROSS_REPO_TOKEN`); verifies by read-back |
| `LEMMAPILOT_OWNER_MERGE_SWEEP` | `false` | Merge Ilak's own PRs in **non-fork owner repos only** when all gates pass (see below) |

**Never enabled:** force-push, altering mathematics, faking proofs, suppressing `sorryAx`, relabeling `verify`, bypassing leases, duplicating an occupied target, touching `#235868`, merging on upstream repos or into forks of upstream projects.

### Owner merge sweep gates

When `LEMMAPILOT_OWNER_MERGE_SWEEP=true` and dry-run is off, a PR merges only if:

- non-draft; targets the repo default branch; mergeable on recheck
- no failing/pending/cancelled checks (or body records verification if no CI)
- Codex review summary completed on the current head SHA with no unresolved findings
- no changes-requested reviews; not a stacked component / stack root with dependents
- no hold/review-only wording
- no mirrored copy in another repo with unresolved findings
- merge commit pinned to head SHA, then read back

Private owner repos may be included only via `PRIVATE_WATCH_REPOS` and are redacted from all public outputs.

## Alerts

- One batched alert per run with exact blocker and next action.
- **Tracking issue** in this repo is created/updated on scheduled runs even when action dry-run is on (uses `github.token`). Sections per run kind (`priority` / `hourly` / `daily-digest` / `parent-watch`) so runs do not clobber each other. Body size is capped.
- **Email** sends only when the finding fingerprint changes, or on the daily digest — never every 5 minutes. Dedupe state is cached across runs (`artifacts/alert_state.json` via Actions cache).

## Parent-merge watch

Auto-detects recently merged owner reductions on the priority upstream and checks whether child proof targets have an official receipt (path on `main`, open owner PR, or live site page). Manual `parent_watch.registrations` in config (or overlay) override/add.

## Artifacts

Workflows upload **compact** redacted JSON only (`snapshot.json`, `findings.json`, …) — not full PR bodies. Private repo names/URLs/titles are stripped before upload.

## Local run

```bash
pip install -e ".[dev]"
export GITHUB_TOKEN=...          # this repo / fallback
export CROSS_REPO_TOKEN=...      # cross-repo reads/writes
python -m lemmapilot_pr_watch discover --mode priority --print-priority --tracking-issue
pytest -q
```

## Public-repo constraints

- No personal email addresses, private repository names, tokens, or private research in commits, issues, logs or artifacts.
- Outreach and X posts are **drafts only**; never sent automatically.
- Related public register: [LemmaPilot-PR-Watch](https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch).
