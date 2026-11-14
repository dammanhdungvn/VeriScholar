## Description

Please provide a clear and concise summary of the changes proposed in this Pull Request.

Fixes #(issue)

## Type of Change

- [ ] 🐛 Bug fix (non-breaking change fixing an issue)
- [ ] ✨ New feature (non-breaking change adding functionality)
- [ ] 💥 Breaking change (fix or feature that would cause existing functionality to not work as expected)
- [ ] 📝 Documentation update
- [ ] 🧹 Refactoring / Code cleanup
- [ ] 🧪 Tests / CI enhancements

## Affected Workspace / Component

- [ ] Deep Reading (`/reading`)
- [ ] Knowledge Graph (`/graph`)
- [ ] Writing Studio (`/writing`)
- [ ] Paper Search & Library (`/search`, `/library`)
- [ ] API & Pure Domain Core (`apps/api`, `packages/core`)
- [ ] DevOps, Deployment & Docs (`deploy/`, `docs/`, `scripts/`)

## Verification Checklist (The 4 Mandatory Gates)

Before submitting your PR, ensure all 4 verification gates pass with 100% exit code 0 (or run `bash scripts/dev/verify.sh`):

- [ ] **Gate 1 (Python Linter & Formatter):** `uv run ruff check . && uv run ruff format --check .`
- [ ] **Gate 2 (Backend & Architecture Boundary Tests):** `uv run pytest`
- [ ] **Gate 3 (Frontend Unit Tests):** `npm --prefix apps/web run test -- --run`
- [ ] **Gate 4 (Frontend Production Build):** `npm --prefix apps/web run build`

## Additional Checklist

- [ ] Commits follow Conventional Commits (`feat(scope): ...`, `fix(scope): ...`).
- [ ] Pure domain isolation in `packages/core` is respected (no imports from `apps/api`, ORM, or web frameworks).
- [ ] No hardcoded secrets, private API keys, or absolute `file:///` URLs were added.
- [ ] Relative markdown links in `docs/` and root `*.md` resolve to existing files.
