FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.17 /uv /bin/uv

# git is required at runtime by app/services/git_reader.py (reads an existing
# codebase from a repo URL to feed spec generation).
RUN apt-get update \
    && apt-get install -y --no-install-recommends git curl ca-certificates \
    && curl -fsSL -o /tmp/packages-microsoft-prod.deb \
       "https://packages.microsoft.com/config/debian/$(. /etc/os-release && echo $VERSION_ID)/packages-microsoft-prod.deb" \
    && dpkg -i /tmp/packages-microsoft-prod.deb && rm /tmp/packages-microsoft-prod.deb \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 unixodbc libgssapi-krb5-2 \
    && apt-get purge -y curl && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Optional dependencies from pyproject.toml.
ARG UV_EXTRAS="--extra mysql --extra sqlite --extra mssql --extra oracle --extra vertex-claude"
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev $UV_EXTRAS

COPY . .
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

# Migrates the configured database (DATABASE_URL or saved in Settings); with none, the app starts in setup mode.
CMD python -m app.db.upgrade && uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
