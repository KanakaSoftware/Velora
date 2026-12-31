APP_NAME = "velora"

# HITL / ADK identifiers
REQUEST_INPUT_FUNCTION_CALL_NAME = "adk_request_input"
AGENTS_STARTING_SENTINEL = "__AGENTS_STARTING__"

# Orchestrator limits
MAX_JUDGE_RETRIES = 3

# Task cards: pm.md longer than this is sent to the extraction agent one epic at a time
TASK_EXTRACT_CHUNK_CHARS = 40_000
HOURS_PER_DAY = 8  # scheduler: hours of work per working day
MAX_HOURS_PER_POINT = 40  # runs.hours_per_point: greater than 0 and at most this
MAX_ESTIMATE_POINTS = 100  # a leaf's estimate: 0 to this, 1 decimal place
PRIORITIES = ("highest", "high", "medium", "low", "lowest")  # Jira's default priorities

# File upload limits
# All files of one message together: they go to the model in one request, about a third larger once encoded.
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

# ── Git repository reading (existing-codebase → spec generation) ──────────────
# Shallow-clones a repo and feeds a bounded text bundle (tree + source excerpts)
# into the same input pipeline uploaded documents already use. Limits keep the
# bundle small enough to sit alongside everything else in the LLM's context.
GIT_CLONE_TIMEOUT_SECONDS = 60
REPO_MAX_FILES = 500            # stop reading file contents past this many files
REPO_MAX_FILE_CHARS = 6_000     # per-file cap; longer files are truncated

# Directories never walked into (build output, deps, VCS internals, caches).
REPO_EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "dist", "build", "out",
    ".venv", "venv", "env", "__pycache__", ".next", ".nuxt", ".turbo",
    ".parcel-cache", "target", "vendor", ".idea", ".vscode", "coverage",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".gradle",
    ".terraform", "bin", "obj", "egg-info",
}

# File extensions whose content is read as text. Anything else still shows
# up in the directory tree (so the model knows it exists) but isn't inlined.
REPO_TEXT_EXTENSIONS = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte",
    ".java", ".kt", ".go", ".rs", ".rb", ".php", ".c", ".h", ".cpp", ".hpp",
    ".cs", ".swift", ".scala",
    ".md", ".mdx", ".txt", ".rst",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env",
    ".html", ".css", ".scss", ".less",
    ".sql", ".graphql", ".proto", ".sh", ".xml",
}

# Extensionless filenames whose content is still worth reading as text.
REPO_TEXT_FILENAMES = {
    "Dockerfile", "Makefile", "Procfile", "LICENSE", "README",
}
