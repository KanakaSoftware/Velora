# Velora

**Turn business requirements into a full set of software design documents, a delivery plan and a task board, using AI agents and the model of your choice.**

[![CI](https://github.com/KanakaSoftware/Velora/actions/workflows/ci.yml/badge.svg)](https://github.com/KanakaSoftware/Velora/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Node.js 20+](https://img.shields.io/badge/node-20%2B-green)
[![License: AGPL-3.0-only](https://img.shields.io/badge/license-AGPL--3.0--only-blue)](LICENSE)

Built with [Google ADK](https://google.github.io/adk-docs/), [LiteLLM](https://docs.litellm.ai/), FastAPI and React.

[Quickstart](#quickstart) · [How it works](#how-it-works) · [Documentation](#documentation)

## What it does

Describe a project in a prompt, upload requirement documents or link an existing git repository. Velora asks clarifying questions, then AI agents built on [Google ADK](https://google.github.io/adk-docs/) write the design documents, and a judge agent checks each one for contradictions before you see it. The project plan becomes a delivery plan and a task board.

## Key features

- **Writes all your specs for you:** Velora generates the specification, the architecture documents (high-level and low-level design, design patterns, UI design, infrastructure), the project plan (work breakdown, requirements traceability, risks) and test plans for the backend, frontend and end-to-end flows.
- **Asks before it assumes:** Velora asks only about what your input leaves unclear, then shows the assumptions it will work from before any document is written.
- **Checked output:** a judge agent reviews every document; if it finds a problem, that agent rewrites its document using the judge's feedback.
- **Reads existing code:** point it at a git repository and it reverse-engineers the specification from the real code.
- **From documents to delivery:** a delivery plan to review, then a task board with story points.
- **Any model:** Gemini, Claude, OpenAI, OpenRouter, a local model (Ollama, vLLM, LM Studio…) or any [LiteLLM](https://docs.litellm.ai/docs/providers) provider.
- **Self-hosted:** your database (PostgreSQL, MySQL/MariaDB, SQLite, SQL Server, Oracle) and your file storage (local, GCS, S3, S3-compatible, Azure).

## Quickstart

### Prerequisites

- **Docker** with Compose (Docker Desktop on Windows and macOS). Nothing else: no Python, uv or Node.
- **An AI model**: an API key for a hosted provider, or a local model server. A local model needs tool support, at least 7B parameters and a 16k-token context (see [Local models](backend/README.md#local-models-ollama-vllm-lm-studio))

### 1. Configure

```bash
git clone <this repository> && cd <its folder>
git update-index --skip-worktree backend/.env frontend/.env   # keeps your values out of commits
```

In `backend/.env`, set `SINGLE_USER_PASSWORD` (and `SINGLE_USER_EMAIL`, default `admin@example.com`). Everything else is optional.

For a team, use `AUTH_PROVIDER=oauth` with the credentials of an OAuth client from your own sign-in provider instead: each person signs in with their own account. See [Sign-in](backend/README.md#sign-in) for the values to set for common providers.

### 2. Start

```bash
docker compose up --build
```

Open `http://localhost:5173` (the backend runs on `http://localhost:8000`). Open both on `localhost`, not `127.0.0.1`, or the sign-in cookie is dropped.

### 3. First run: Settings

Sign in, then open **Settings**:

1. **Your database**: SQLite needs nothing installed (give it a name), or enter the connection details of your own database. The backend tests the connection, creates the tables and starts using it right away. Each user attaches their own database; your projects, runs and the settings below are kept in it.
2. **AI model**: pick a provider, enter the model name and key, and save. Runs can start from now on.
3. **File storage** (optional): files go to `backend/data/` until you set cloud storage (GCS, S3, an S3-compatible service or Azure): enter the bucket's URL (such as `gs://my-bucket`) and its keys. See [Storage](backend/README.md#storage) for what each provider needs, including a Google service account key.

You can set any of these in `backend/.env` instead (see [Configuration](backend/README.md#configuration)). With `DATABASE_URL` set there, every user shares that one database.

## Using Velora

1. **Start a run** in a project: describe what you want to build, attach documents and/or a git repository, and set the start and target end dates. If you add a repository, Velora reads its code to write the specification. Use an http(s) URL; a token for a private repository is used once and never stored.
2. **Answer the questions.** Velora asks only about what your input leaves open, then shows the assumptions it will work from.
3. **Read the documents** as the agents finish them. Send feedback to have them revised.
4. **Review the delivery plan,** then track the work on the **task board.**

## How it works

```mermaid
flowchart LR
    A[Prompt, documents,<br/>git repository] --> B[Clarifying questions<br/>and assumption review]
    B --> C[Agents run in stages]
    C --> D{Judge check}
    D -- issue found --> C
    D -- ok --> E[Documents]
    E -- your feedback --> C
    E --> F[Delivery plan review]
    F --> G[Task board]
```

- [orchestrator/](backend/app/orchestrator/) asks the clarifying questions, runs the agents in stages and handles your feedback.
- [judge/](backend/app/judge/) reviews each agent's output; an agent with an issue is rerun with the judge's finding.
- `task_extractor` turns the project plan into task cards.

<details>
<summary>The agents (<a href="backend/app/agents/">backend/app/agents/</a>)</summary>

| Agent | Produces |
|---|---|
| `specification` | Consolidated technical/product specification |
| `hld` | High-Level Design |
| `lld` | Low-Level Design |
| `design_patterns` | Design patterns documentation |
| `ui_design` | UI design documentation |
| `project_management` | Implementation plan, work breakdown, requirements traceability, risks |
| `infra` | Infrastructure documentation |
| `backend_testing` | Backend test plan |
| `frontend_testing` | Frontend test plan |
| `e2e_testing` | End-to-end test plan |

</details>

## Repository layout

```
.
├── frontend/          # React 19 + Vite + TypeScript + Tailwind v4 + shadcn/ui
└── backend/           # Python 3.12+ FastAPI + Google ADK agent orchestrator
```

## Documentation

- [backend/README.md](backend/README.md): configuration, databases, model providers and local models, git repositories, storage, running tests.
- [frontend/README.md](frontend/README.md): frontend stack, layout, scripts and environment.
- API reference: `http://localhost:8000/docs` (Swagger UI) while the backend runs.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup, branches and the pull request process, and follow our [Code of Conduct](CODE_OF_CONDUCT.md).

## License

Velora is licensed under the [GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only).

If you modify Velora and let people use it over a network, you must offer them the source code of your modified version under the same license.
