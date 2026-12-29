# Source of governing workflow files

Copied unmodified from the public repository:

- Repository: https://github.com/ilakkmanoharan/UniversalProbabilisticStateAssignmentModel
- Path: `research/workflow/`
- Source commit (main tip at copy time): `367bc4543c675deebba922bb880292403f41c6ab`

## Files copied unmodified

| File | Role |
|---|---|
| [FLOWCHART.md](FLOWCHART.md) | Governing end-to-end workflow flowchart |
| [RULEBOOK.md](RULEBOOK.md) | Unified rulebook v1.0 |
| [AGENTS.md](AGENTS.md) | Sibling instructions referenced by the workflow folder |
| [README.md](README.md) | Sibling overview for the shared workflow package |
| [SPECIFICATION.md](SPECIFICATION.md) | Sibling specification |
| [RELEASE.md](RELEASE.md) | Sibling offline-suite release note |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Sibling deployment note |
| [ROUTING_PUBLIC.json](ROUTING_PUBLIC.json) | Public routing inventory |

`FLOWCHART.md` and `RULEBOOK.md` contain no relative links. The sibling files above were copied so that relative links among them (for example from `AGENTS.md` and `README.md` to `RULEBOOK.md`, `SPECIFICATION.md` and `FLOWCHART.md`) resolve in this repository, and so that [DESIGN.md](../../DESIGN.md) section 7 paths under `research/workflow/` remain readable here.

## Not copied (remain at the source commit)

Reference tooling and fixtures stay at the source repository for this documentation-only copy:

- `researchctl.py`, `render_drafts.py`, `verify_isolated.py`
- `requirements-pdf.txt`, `.gitignore`, `SHA256SUMS`
- `examples/`, `tests/`

See: https://github.com/ilakkmanoharan/UniversalProbabilisticStateAssignmentModel/tree/367bc4543c675deebba922bb880292403f41c6ab/research/workflow
