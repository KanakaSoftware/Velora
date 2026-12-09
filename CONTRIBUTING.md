# Contributing to Velora

Thanks for helping improve Velora. This guide covers how to set up the project and get a pull request merged.

By taking part you agree to follow our [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to contribute

- **Report a bug** or **suggest a feature** with the [issue templates](https://github.com/KanakaSoftware/Velora/issues/new/choose).
- **Report a security issue** privately by email to **praneet.nadkar@kanakasoftware.com**. Don't open a public issue for it.
- **Fix a bug or build a feature.** For anything larger than a small fix, open an issue first so we can agree on the approach before you write the code.
- **Improve the docs:** the READMEs, setup steps and error messages.
- **Improve the agents:** their prompts and behaviour. Include an example input and the output before and after your change.

## Development setup

To just run Velora, follow the [README Quickstart](README.md#quickstart) (Docker Compose).

To change the code, run the backend and frontend directly. You need Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node.js 20+:

```bash
# Backend
cd backend
uv sync --extra sqlite            # add the extras for the databases you use
                                  # in .env, set SINGLE_USER_PASSWORD
uv run uvicorn main:app --reload  # http://localhost:8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

Both folders come with a `.env` file. Fill in your own values there, and run this once after cloning so they are never committed:

```bash
git update-index --skip-worktree backend/.env frontend/.env
```

Open both on `localhost`, not `127.0.0.1`, or the sign-in cookie is dropped. [backend/README.md](backend/README.md) covers configuration, sign-in, databases and models.

Never commit secrets: real values in the `.env` files, Google key files (`backend/credentials/`, `service-account.json`), `backend/instance/` and `backend/data/` stay out of git.

## Running the checks

Pull requests must pass [CI](.github/workflows/ci.yml). Run the same checks before you push:

```bash
cd backend && uv run pytest                       # set TEST_DATABASE_URL to run the DB tests, see below
cd ../frontend && npm run lint && npm run typecheck && npm run test && npm run build
```

The backend's database tests need `TEST_DATABASE_URL`, an empty throwaway Postgres database; [backend/README.md](backend/README.md#tests) shows how to start one. Without it those tests are skipped, so a green local run can still fail in CI.

## Branches and commits

- Branch from `main` and open your pull request **against `main`**. Keep your branch up to date with `main` before asking for review.
- Name your branch by type: `feat/…`, `fix/…`, `docs/…`, `chore/…`, `refactor/…`, `test/…` (for example `feat/docker-compose`).
- Write commit messages in the [Conventional Commits](https://www.conventionalcommits.org/) style, as the history already does:

  ```
  feat: run Velora with docker compose
  fix: skip mermaid state diagrams that hang the renderer
  docs: rewrite READMEs for Velora
  ```

## Contributor License Agreement (CLA)

Before we can merge your first pull request, you need to sign our [Contributor License Agreement](CLA.md). You keep the copyright in your work; the CLA gives Kanaka Software a licence to use and distribute it, and confirms that you have the right to contribute it.

Signing takes one comment, and you only do it once:

1. Open your pull request. The **CLA** check posts a comment with a link to the agreement.
2. Read [CLA.md](CLA.md), then reply on the pull request with exactly:

   ```
   I have read the CLA Document and I hereby sign the CLA
   ```

3. The check turns green. Your signature is recorded and covers all your future pull requests.

If the check doesn't update, comment `recheck`. Everyone who authored a commit in the pull request must sign, so make sure your commits use an email address linked to your GitHub account (`git config user.email`). If you contribute as part of your job, check that your employer agrees first (see section 7 of the CLA).

## Pull request process

1. Keep each pull request to one change. Split unrelated work into separate pull requests.
2. Fill in the pull request template: what changed, why, how you tested it and any linked issue (`Closes #123`).
3. Add screenshots or a short recording for UI changes.
4. Update the docs (`README.md`, `backend/README.md`, `frontend/README.md`, the `.env` files) when you change setup, configuration or behaviour.
5. A maintainer reviews the pull request. Reply to the comments by pushing new commits; we merge when it is approved.

## Licence

Velora is licensed under [AGPL-3.0-only](LICENSE). Contributions are accepted under the [Contributor License Agreement](CLA.md), which you sign on your first pull request.
