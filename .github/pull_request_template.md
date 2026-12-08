<!--
Thanks for contributing! Please target the `main` branch.
See CONTRIBUTING.md for setup and checks. Never include secrets in a PR.
-->

## What does this change?

<!-- A short summary of the change. -->

## Why?

<!-- The problem it solves. Link the issue, e.g. "Closes #123". -->

Closes #

## Type of change

- [ ] Bug fix
- [ ] New feature
- [ ] Agent / prompt / judge change
- [ ] Refactor (no behaviour change)
- [ ] Docs
- [ ] Build, Docker, CI or dependencies
- [ ] Breaking change (setup, configuration, sign-in, API or database schema)

## How was it tested?

<!-- What you ran and what you checked by hand. For agent changes, include the input and the output before and after. -->

- [ ] `cd backend && uv run pytest`
- [ ] `cd frontend && npm run lint && npm run typecheck && npm run test`
- [ ] Database tests run with `TEST_DATABASE_URL` set (if the database code changed)
- [ ] `docker compose up --build` still starts (if Docker files changed)
- [ ] Tested by hand in the running app

## Screenshots

<!-- For UI changes: before and after. Delete if not relevant. -->

## Checklist

- [ ] The branch is based on `main` and the PR targets `main`.
- [ ] Commit messages follow Conventional Commits (`feat:`, `fix:`, `docs:` …).
- [ ] I have signed the [Contributor License Agreement](https://github.com/KanakaSoftware/Velora/blob/main/CLA.md), or will sign it when the CLA check asks.
- [ ] I added or updated tests for the behaviour I changed.
- [ ] I added an Alembic migration for any schema change.
- [ ] I updated the docs and the `.env` files for any setup or configuration change.
- [ ] No secrets are included: the `.env` files have no real values, and no key files or `instance/` data are added.
