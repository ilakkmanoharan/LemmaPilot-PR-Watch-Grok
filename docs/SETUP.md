# Setup — LemmaPilot PR-Watch automation

This repository is the public home for LemmaPilot PR-Watch. Workflows run on **standard GitHub-hosted runners** only (zero-cost CI plan).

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

Default Actions `github.token` is scoped to **this** repository. Discovery and actions on `lefttosolve2/open-math-agents` need a token that can read (and optionally write) those repos. Suggested fine-grained scopes: Pull requests read (write only if enabling actions); Contents read; Metadata read.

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

## Repository variables (historical implementation; cross-repo overrides disabled)

All writes default to **dry-run**. Set repository **Variables** (Settings → Secrets and variables → Actions → Variables):

| Variable | Default | Effect |
|---|---|---|
| `LEMMAPILOT_DRY_RUN` | `true` | When `false`, allow enabled write actions |
| `LEMMAPILOT_MARK_DRAFT_READY` | `false` | Mark ready drafts non-draft (GraphQL `markPullRequestReadyForReview`, verified) |
| `LEMMAPILOT_REFRESH_STALE` | `false` | Refresh stale/behind PRs via update-branch (fork heads supported); skips `[batch]` PRs; one refresh per head; not for bare CI failures |
| `LEMMAPILOT_OPEN_SUBMISSION` | `false` | Open a prepared upstream PR after occupancy + exact hash checks (requires `CROSS_REPO_TOKEN`); verifies with exact receipt identity. Stay off by default — a separate hourly assistant may submit official proofs; never duplicate. |
| `LEMMAPILOT_OWNER_MERGE_SWEEP` | `false` | Merge Ilak's own PRs in **non-fork owner repos only** when all gates pass (see below) |
| `LEMMAPILOT_PREPARED_SUBMISSIONS` | empty | JSON list of pre-approved prepared submissions (`upstream`, `target`, `head`, `content_sha256`, `verified: true`, optional `parent_pr`/`title`). May also be a secret. Dry-run reports what would be submitted. |

**Never enabled:** force-push, altering mathematics, faking proofs, suppressing `sorryAx`, relabeling `verify`, bypassing leases, duplicating an occupied target, touching `#235868`, merging on upstream repos or into forks of upstream projects. Ambiguous `POST /repos/.../merges` fallback is never authorized.

### Owner merge sweep gates

When `LEMMAPILOT_OWNER_MERGE_SWEEP=true` and dry-run is off, a PR merges only if:

- author is present and equals the configured owner login
- non-draft; targets the repo default branch; mergeable on recheck
- branch protection respected (`mergeable_state` not blocked/dirty/behind/unstable)
- current-head CI positively `success` (unknown CI is never a pass; body keywords alone do not authorize)
- Codex **bot** review summary on the **exact** current head SHA with no unresolved findings
- no unresolved review threads (GraphQL; fail closed if coverage unavailable)
- no changes-requested reviews; not a stacked component / stack root with dependents
- no hold/review-only wording
- no mirrored copy in another repo with unresolved findings
- merge commit pinned to head SHA, then read back

Private repository names stay out of this public observer's scan set and are redacted from all public outputs.

### Prepared upstream submission gates

When `LEMMAPILOT_OPEN_SUBMISSION=true` and dry-run is off, a submission opens only if:

- `content_sha256` is present and `verified: true` records owner verification for that hash
- live head-tip bytes match that hash
- occupancy is known and free (unknown occupancy refuses)
- parent is merged when `parent_pr` is set; child status is free when scanned
- post-create exact receipt identity passes (author, state, path, bytes/blob)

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
- **free** — no such receipt

`https://lefttosolve.com/p/<problem>` is the problem page and is live whether or not a child was submitted. A page `200` is never treated as a receipt. Site receipts are accepted only from `/r/<seq>` (or the public receipt log) when handle, exact path, and live state match ([join.txt](https://lefttosolve.com/join.txt), `tools/site_batch.sh`).

P0 alerts fire only for a **free** child that Ilak has already prepared (matching file on a fork branch or owner repo). Other free children are listed at lower severity. Manual `parent_watch.registrations` still override/add.

When a parent is merged and a listed child is free, `prepared_submissions` (config or `LEMMAPILOT_PREPARED_SUBMISSIONS`) is opened only if submission is enabled; otherwise the run reports what would be submitted. The prepared file must exist on the head branch at the target path with a matching approved `content_sha256`. Official delivery attestation for a PR receipt requires author, state, exact path, and exact bytes/hash — occupancy signals (including verified site `/r/<seq>` receipts) are separate from byte-exact delivery proof.

Owner authorization (2026-12-29): the scheduled pipeline is authorized to run; write actions remain off by default.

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
