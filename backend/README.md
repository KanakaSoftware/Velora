# Velora backend

FastAPI service that runs Velora's AI agent pipeline (Google ADK) and stores projects, runs and documents.

To get started, see the [root README](../README.md). This page is the reference for configuring the backend.

API reference: `http://localhost:8000/docs` (Swagger UI) while the server runs.

## Configuration

Set your values in `.env`. Everything in it is optional except the sign-in settings (see [Sign-in](#sign-in)); [.env](.env) documents every variable. `.env` is read at startup, so restart the backend after changing it.

The database, the AI model and the file storage can be set in the app's **Settings** or in `.env`. If you set one of these in `.env` (`DATABASE_URL`, `DEFAULT_MODEL`, `STORAGE_URL`), it overrides Settings, and Settings shows that section as locked ("managed by the server config").

The database works in one of two modes:

- **Per-user mode** (`DATABASE_URL` not set): each user attaches their own database in Settings, and their projects, runs, documents and tasks are kept there. A user without a database can only open Settings. Several users may attach the same database; each still sees only their own projects.
- **Shared mode** (`DATABASE_URL` set): every user uses that one database.

In both modes the AI model (with its key) and the file storage are per user: each user sets their own in Settings, and no one can see, use or overwrite another user's. `DEFAULT_MODEL` and `STORAGE_URL` in `.env` apply to everyone.

With `DATABASE_URL` set, apply the migrations yourself after cloning and after pulling changes that add a migration:

```
uv run alembic upgrade head
```

A database attached in Settings is migrated when it's saved, and again on its first use after each restart. ADK creates its own session tables on first use.

### Sign-in

`AUTH_PROVIDER` in `.env` picks how users sign in:

- **`single`** (default): for one person. Set `SINGLE_USER_EMAIL` and `SINGLE_USER_PASSWORD`.
- **`oauth`**:for a team, signing in through your own OpenID Connect provider. Register Velora as an app there, with the redirect URI `http://localhost:8000/v1/auth/callback` (or your backend's address), then set:

  ```bash
  AUTH_PROVIDER=oauth
  OAUTH_CLIENT_ID=<the app's client ID>
  OAUTH_CLIENT_SECRET=<the app's client secret>
  OAUTH_DISCOVERY_URL=<the provider's /.well-known/openid-configuration URL>
  OAUTH_PROVIDER_NAME=<optional: the name on the sign-in button>
  OAUTH_REDIRECT_URI=https://<your backend>/v1/auth/callback   # optional locally; set it in production
  ```

  The provider must send a verified `email` in the ID token. Anyone it lets sign in can use Velora, so restrict sign-in at the provider.

**Same site.** The frontend and backend must be on the same site: the same host name with different ports
(`localhost:5173` and `localhost:8000`), or one domain and its subdomains. `localhost` and `127.0.0.1` are different
sites, so use the same host name in the browser, in `CORS_ORIGINS` and in the frontend's `VITE_API_BASE_URL`.
Otherwise the browser drops the sign-in cookie and users are signed out every 15 minutes.

**If sign-in fails,** compare the redirect URI in the backend's `auth.redirect_uri` log line with the one registered at the provider. "Sign-in isn't set up correctly" usually means a wrong `OAUTH_CLIENT_SECRET`.

#### Google

In Google Cloud Console → **APIs & Services → Credentials**, create an OAuth client of type **Web application** and add the redirect URI. To limit sign-in to your Workspace, make the consent screen **Internal**.

```bash
OAUTH_CLIENT_ID=<…>.apps.googleusercontent.com
OAUTH_CLIENT_SECRET=<client secret>
OAUTH_DISCOVERY_URL=https://accounts.google.com/.well-known/openid-configuration
OAUTH_PROVIDER_NAME=Google
```

#### Microsoft Entra ID

Only single-tenant apps work. The server won't start with a `common`, `organizations` or `consumers` URL.

1. **App registrations → New registration:** *Accounts in this organizational directory only*, redirect URI on platform **Web**.
2. **Certificates & secrets → New client secret:** copy its **Value** (not the Secret ID) into `OAUTH_CLIENT_SECRET`. Renew it before it expires.
3. **Token configuration → Add optional claim:** token type **ID**, then `email` and `xms_edov`.
4. Each user needs an **Email** on a domain verified in the tenant.

```bash
OAUTH_CLIENT_ID=<Application (client) ID>
OAUTH_CLIENT_SECRET=<secret Value>
OAUTH_DISCOVERY_URL=https://login.microsoftonline.com/<tenant ID>/v2.0/.well-known/openid-configuration
OAUTH_PROVIDER_NAME=Microsoft
```

## Optional extras

The base install covers PostgreSQL and the hosted model providers. Other databases, and Claude on Google Cloud, need an extra:

```bash
uv sync --extra mysql                    # one extra
uv sync --extra mysql --extra sqlite     # several
uv sync --all-extras                     # all of them
```

**List every extra you need in the same command.** `uv sync` makes the environment match exactly what you ask for, so a later plain `uv sync` (or `uv sync --extra sqlite`) uninstalls the extras you didn't name. If the backend later reports a missing driver module (e.g. `No module named 'aiomysql'`), re-run `uv sync` with your extras.

## Databases

You can use any relational database that SQLAlchemy supports, with its async driver:

| Database | Driver | Install |
| --- | --- | --- |
| PostgreSQL | `asyncpg` | included |
| MySQL / MariaDB | `aiomysql` | `uv sync --extra mysql` |
| SQLite | `aiosqlite` | `uv sync --extra sqlite` |
| SQL Server | `aioodbc` | `uv sync --extra mssql`, plus Microsoft's **ODBC Driver 18 for SQL Server** on the machine |
| Oracle | `oracledb` | `uv sync --extra oracle` |

Driver options (SSL, ODBC driver name…) go through the **URL** option in Settings.

**SQLite:** in Settings, give the database a name; the file is `data/databases/<name>.db`. In `.env`, use
`DATABASE_URL=sqlite+aiosqlite:///data/databases/velora.db` (relative to the backend folder). In Docker, the file must
be in the data folder; any other absolute path stops the backend at startup.

**A database on your machine** is entered as `localhost`, also when the backend runs in Docker: it connects through
`host.docker.internal` and connection errors name both addresses.

**SQL Server:**

- Turn on snapshot reads once, on the new database: `ALTER DATABASE velora SET READ_COMMITTED_SNAPSHOT ON;`.
  Without it, a read waits while another transaction writes the same rows; background runs write often, so pages can
  load slowly during a run.
- Text is stored as `VARCHAR`: characters outside the database's code page (for example Hindi, Chinese or emoji) are
  saved as `?`.

**Changing your database later** (per-user mode) applies from your next action, with no restart. Change it when none
of your runs is in progress. Nothing is copied: the new database starts with no projects, runs or settings (model and
storage are stored in the database), and the old data stays where it was; switching back shows it again.

## Models

Set the model in Settings: Gemini (API key), Anthropic, OpenAI, OpenRouter, an OpenAI-compatible server (vLLM,
LM Studio…), Ollama, or any LiteLLM `provider/model` name. A new model is used from the next step; a step already
running finishes with the model it started with.

Or set `DEFAULT_MODEL` and the provider's key in `.env`, then restart. `.env` lists the keys for each provider.

- `gemini-…` works out of the box (Vertex service account or `GOOGLE_API_KEY`). Gemini on Vertex AI can only be set
  in `.env`.
- **Claude with an Anthropic API key:** use `anthropic/claude-…` with `ANTHROPIC_API_KEY`. A bare
  `claude-…` name is Claude on Google Cloud (`uv sync --extra vertex-claude`) and ignores `ANTHROPIC_API_KEY`.
- **Ollama in `.env`:** use `ollama_chat/<model>`, not `ollama/<model>`, and set `OLLAMA_API_BASE`.
- On Windows, if LiteLLM fails with a `UnicodeDecodeError`, set `PYTHONUTF8=1`.

### Local models (Ollama, vLLM, LM Studio…)

A local model works only if it meets the requirements below. Otherwise runs fail partway, usually because a reply
isn't the JSON the app expects. Such a run fails with "The AI model's reply couldn't be used, even after a retry"
(`model_output_error`).

- **Tool calls:** the agents call a tool, so the model must support tools (look for the **tools** tag on
  [ollama.com/library](https://ollama.com/library)).
- **No thinking models:** models that write their reasoning first (e.g. `deepseek-r1`, `qwen3` with thinking on)
  break the structured replies.
- **Size:** 7B or larger. Smaller models connect fine but often fail to produce usable replies.
- **Context:** at least 16k tokens. Ollama's default is smaller and cuts longer prompts off without an error. Set
  `OLLAMA_CONTEXT_LENGTH=16384` (or more) for the Ollama server, or `PARAMETER num_ctx 16384` in a Modelfile.

For Ollama, **Test connection** in Settings checks these, using the model details Ollama reports. It returns
`warnings` when the model lacks tools, is a thinking model, is under 7B, or has a small or unknown context. These are
warnings only; you can still save the model. Good starting points: `qwen2.5:7b`, or `qwen2.5:14b` with 16 GB of GPU
memory.

## Git repositories

A run can read an existing codebase from a git repository. The backend shallow-clones it with the `git` binary
(already in the Docker image; install it yourself otherwise).

- Only `http(s)` URLs are accepted; SSH and other git transports are rejected. Without a branch, the repository's
  default branch is used.
- A token for a private repository is used once for the clone and never stored or logged.
- `.git`, build output and dependency folders are skipped.
- Large repositories are cut down to fit the model's context (16 000 characters for a model LiteLLM doesn't know).
  `REPO_MAX_TOTAL_CHARS` sets a different limit.

## Storage

Files go to the `./data` folder (`backend/data`, with or without Docker) unless cloud storage is set. Cloud storage is
set either per user in **Settings → Storage**, or for everyone with `STORAGE_URL` in `.env` (Settings then shows the
section as locked). Documents saved before a storage change stay in the old storage and won't open after it.

The storage URL is always the address of the bucket or container, never a file path. Add a folder after it to keep
Velora's files under that folder (`gs://velora-docs/velora`). `STORAGE_URL` takes only `gs://`, `s3://` and `az://`
URLs; anything else stops the backend at startup.

| Provider | Storage URL | Settings: fields shown for that URL | `.env` |
| --- | --- | --- | --- |
| Google Cloud Storage | `gs://<bucket>` | **Service account JSON**: paste the text of the key file | `STORAGE_URL=gs://<bucket>` and `GOOGLE_APPLICATION_CREDENTIALS=credentials/<key>.json` |
| Amazon S3 | `s3://<bucket>` | Region, Access key ID, **Secret access key** | `STORAGE_URL=s3://<bucket>`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` |
| S3-compatible (MinIO, R2…) | `s3://<bucket>` | As S3, plus Endpoint | As S3, plus `AWS_ENDPOINT` |
| Azure Blob Storage | `az://<container>` | Account, **Account key** | `STORAGE_URL=az://<container>`, `AZURE_STORAGE_ACCOUNT_NAME`, `AZURE_STORAGE_ACCOUNT_KEY` |

In Settings, the key fields appear once the URL is typed. Secrets (in bold) are stored encrypted and shown afterwards
only as set, with their last 4 characters; leave one empty when saving again to keep it.

### Google Cloud Storage with a service account key

1. In the Google Cloud console, create the bucket (Velora doesn't create it) and a service account with the
   **Storage Object Admin** role on that bucket. **Test connection** writes, reads back and deletes a check file, so
   the account needs to create, read and delete objects.
2. Create a JSON key for the service account and download it.
3. Then either:
   - **In Settings → Storage:** choose Cloud storage, enter `gs://<bucket>` as the storage URL, open the key file in a
     text editor and paste all of it into **Service account JSON**, then **Test connection** and **Save**.
   - **In `.env`, for everyone:** put the key file in `backend/credentials/` and set
     `STORAGE_URL=gs://<bucket>` and `GOOGLE_APPLICATION_CREDENTIALS=credentials/<key>.json`. Restart the backend
     (`docker compose up -d backend` with Docker). The path goes in `GOOGLE_APPLICATION_CREDENTIALS`, never in
     `STORAGE_URL`.

`backend/credentials/` is ignored by git and kept out of the Docker image, whatever the key file is called; the
container reads it through a read-only mount. The same relative path works with and without Docker.

If **Test connection** fails, its message says whether the bucket wasn't found (check the name) or access was denied
(check the service account's role on the bucket).

## Tests

```
uv run pytest
```

Database tests run against `TEST_DATABASE_URL`, a separate, empty Postgres database: the tests drop their
tables when they finish, so never point it at a database you care about. They are skipped when it isn't set.
The quickest way is Docker (port 5433, so it doesn't clash with a Postgres already on 5432; next time run
`docker start velora-test-db`):

```bash
docker run -d --name velora-test-db -p 5433:5432 \
  -e POSTGRES_USER=velora -e POSTGRES_PASSWORD=test-db-pass -e POSTGRES_DB=velora_test postgres:16
```

Then set `TEST_DATABASE_URL=postgresql+asyncpg://velora:test-db-pass@localhost:5433/velora_test` in `.env`.
With your own Postgres, create the database instead (e.g. `createdb velora_test`).

Tests that call Gemini are skipped unless `GOOGLE_API_KEY` is set.
