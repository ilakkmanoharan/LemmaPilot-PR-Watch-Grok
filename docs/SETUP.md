# Setup — LemmaPilot PR-Watch automation

This repository is the public home for LemmaPilot PR-Watch. Workflows use standard GitHub-hosted runners. Run only within confirmed included allowance and zero paid-overage policy.

## Enable Actions

1. Open **Settings → Actions → General** and allow GitHub Actions workflows.
2. Ensure **Actions permissions** can create issues (for the deduplicated tracking issue).
3. Merge the workflows under `.github/workflows/`:
   - `priority-watch.yml` — every **5 minutes** (GitHub cron minimum; platform limitation). Scans only the priority upstream (`lefttosolve2/open-math-agents`) to stay within API rate limits.
   - `hourly-scan.yml` — hourly full scan + parent-merge watch (observation only)
   - `daily-digest.yml` — daily digest (~08:00 America/Chicago / 14:00 UTC CST anchor)
   - `ci.yml` — unit tests on push/PR

Scheduled workflows only run on the default branch after merge. Live watch workflows do **not** run on branch pushes (CI tests still do).

Concurrency groups use `cancel-in-progress: false` so an in-progress run is not cancelled mid-write.

## Required and optional secrets

| Secret | Required? | Purpose |
|---|---|---|
| `GITHUB_TOKEN` | Automatic (`github.token`) | Write the tracking issue **in this repo**. Workflows set `GITHUB_TOKEN: ${{ github.token }}` separately from the cross-repo token. |
| `CROSS_REPO_TOKEN` | Recommended | Fine-grained PAT (or GitHub App installation token) exported as env `CROSS_REPO_TOKEN`. Used for discovery only; the observer client refuses mutation. **Must keep this name** — do not only remap it onto `GITHUB_TOKEN`, or cross-repo checks that look for `CROSS_REPO_TOKEN` will fail. |
| `PRIVATE_WATCH_REPOS` | Optional | Comma-separated private repo slugs for monitoring. **Never** commit these names. The automation redacts names, PR URLs and titles from logs, job summaries, tracking issues, artifacts and outreach. |
| `ALERT_EMAIL_TO` | Optional | Alert recipient (secret only). |
| `ALERT_SMTP_HOST` / `ALERT_SMTP_PORT` / `ALERT_SMTP_USER` / `ALERT_SMTP_PASSWORD` / `ALERT_EMAIL_FROM` | Optional | SMTP channel. Email enables automatically when `ALERT_EMAIL_TO` + host + user are present. |

### Why `CROSS_REPO_TOKEN`?

Default Actions `github.token` is scoped to **this** repository. Discovery on `lefttosolve2/open-math-agents` needs read-only access. Suggested fine-grained scopes: Pull requests read; Contents read; Metadata read. Never grant this observer cross-repository writes.

## Single central writer — current policy

The scheduled public workflows are observers, not a delivery or merge worker.
All four cross-repo action classes are hard-disabled by the policy guard and
the cross-repo client is read-only, even when old variables are set. The
scheduled workflows neither accept prepared-submission variables/secrets nor
invoke action/merge commands. Use the existing central hourly worker for exact
eligible official delivery, review-aware owner merges and private prepared
metadata. The historical implementation and tests below explain why flags or
hash checks alone cannot authorize official delivery. The local tracking issue
is distinct and uses only the local token.

## Disabled historical controls

The former draft promotion, branch refresh, prepared upstream submission and
owner merge flags cannot enable those operations. Prepared-submission metadata
belongs exclusively to the central worker. The REST client itself permits
only creation or update of a tracking issue in this exact observer repository;
GraphQL mutations are disabled. Manual invocations use an explicitly supplied
local `GITHUB_TOKEN` limited to the observer repository's issue scope. No
`GH_TOKEN` fallback enables issue writes. Do not enable scheduled or writing
features unless independently authorized and budget-safe.

### Accompanying paper readiness

Readiness flags research PRs that lack an accompanying paper file (PDF/TeX/Markdown manuscript) and have no linked publication or `Associated publications` section in the body. Configurable via `readiness.accompanying_paper` in `config/default.yaml`. Uses already-fetched title/body/files only (no extra API calls).

## Alerts

- One batched alert per run with exact blocker and next action.
- **Tracking issue** in this repo is created/updated on scheduled runs even when action dry-run is on (uses `github.token`). Sections per run kind (`priority` / `hourly` / `daily-digest` / `parent-watch`) so runs do not clobber each other. Body size is capped.
- **Email** sends only when **that run kind's** finding fingerprint changes, or on the daily digest — never every 5 minutes. Priority and hourly keep separate fingerprints so they do not alternate and resend. Dedupe state is cached across runs (`artifacts/alert_state.json`) with a **unique cache key per run** and `restore-keys` for the previous state. The tracking issue also stores per-kind fingerprint markers so a cache miss does not resend an unchanged batch.

## Parent-merge watch

For each recently merged owner reduction, the watcher reads the reduction file and enumerates its `H1`..`Hn` declarations. Each child is classified separately:

- **submitted by Ilak** — that child's proof or reduction is on upstream `main`, an open upstream PR contains the file, a pending owner PR matches the child node, or a **verified** live site receipt matches author and exact path
- **occupied by someone else** — same receipts, different author
- **apparently unoccupied** — no matching occupancy found in bounded reads; not verified eligibility
- **occupancy unknown** — a read/search failed or coverage incomplete; do not submit
- **occupied, author unknown** — main file observed but credit not confirmed; do not duplicate or assign credit

`https://lefttosolve.com/p/<problem>` is the problem page and is live whether or not a child was submitted. A page `200` is never treated as a receipt. Site receipts are accepted only from `/r/<seq>` (or the public receipt log) when handle, exact path, and live state match ([join.txt](https://lefttosolve.com/join.txt), `tools/site_batch.sh`).

P0 alerts fire only for a **free** child that Ilak has already prepared (matching file on a fork branch or owner repo). Other free children are listed at lower severity. Manual `parent_watch.registrations` still override/add.

The observer never submits a prepared child. A transient GitHub 5xx on a GET
permits at most one short retry; throttling and mutations are not retried.
If an author lookup fails, preserve observed occupancy with unknown attribution.
If occupancy reads fail, report incomplete coverage rather than a free target.
The central hourly worker independently checks exact registration, lease,
overlap, checker/toolchain/axioms and byte-exact official delivery receipt.
Do not start an additional writer.

## Artifacts

Workflows upload **compact** redacted JSON only (`snapshot.json`, `findings.json`, …) — not full PR bodies. Private repo names/URLs/titles are stripped before upload.

## Local run

```bash
pip install -e ".[dev]"
export GITHUB_TOKEN=...          # explicitly scoped local issue token
export CROSS_REPO_TOKEN=...      # read-only cross-repo token
python -m lemmapilot_pr_watch discover --mode priority --print-priority --tracking-issue
pytest -q
```

## Public-repo constraints

- No personal email addresses, private repository names, tokens, or private research in commits, issues, logs or artifacts.
- Outreach and X posts are **drafts only**; never sent automatically.
- Related public register: [LemmaPilot-PR-Watch](https://github.com/ilakkmanoharan/LemmaPilot-PR-Watch).
