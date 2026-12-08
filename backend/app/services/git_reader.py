"""
Git repository reader — turns an existing codebase into text input for the
spec-generation pipeline.

This mirrors how uploaded documents already work (see
app/api/v1/endpoints/workflow.py::_extract_text_from_files): produce a bounded
text bundle and merge it into the same `effective_message` that flows into
pick_my_brain -> requirements_builder -> specification/hld/lld/etc. No new
agent or tool is needed — the specification agent's instruction already
treats codebase artifacts (TODOs, FIXMEs, commented-out code) as non-authoritative
context rather than requirements, so it is safe to hand it real source directly.

Implementation notes:
  - Shells out to the system `git` binary (present in most dev environments;
    the Docker image installs it explicitly — see Dockerfile) rather than a
    pure-Python git library, since a plain `git clone --depth 1` is simpler,
    well-understood, and needs no extra dependency.
  - Runs git in a worker thread (subprocess.Popen, not asyncio subprocesses,
    which the Selector event loop on Windows can't start) with an explicit
    argument list (never shell=True) and a strict http(s)-only URL check, so
    untrusted input can't reach a shell or an unexpected git transport
    (e.g. `ext::`, `file://`).
  - GIT_TERMINAL_PROMPT=0 stops git from hanging on an interactive credential
    prompt for a private repo with no/expired token — it fails fast instead.
"""
import asyncio
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

from app.core.constants import (
    GIT_CLONE_TIMEOUT_SECONDS,
    REPO_EXCLUDED_DIRS,
    REPO_MAX_FILES,
    REPO_MAX_FILE_CHARS,
    REPO_TEXT_EXTENSIONS,
    REPO_TEXT_FILENAMES,
)
from app.core.llm import repo_char_limit
from app.core.logging_config import get_logger

logger = get_logger(__name__)

_BINARY_SNIFF_BYTES = 2048
_KILL_WAIT_SECONDS = 5
_STDERR_LOG_CHARS = 500


class GitReadError(Exception):
    """Raised for any repository read failure — bad URL, auth, network, timeout,
    or a repo with nothing readable in it. The message is safe to surface to the
    end user (never includes the access token)."""


@dataclass
class RepoContent:
    tree: str            # newline-separated relative file paths (full structure)
    content: str          # concatenated "=== path ===\n<text>" blocks, bounded
    file_count: int       # number of files whose content was included
    truncated: bool       # True if REPO_MAX_FILES/repo_char_limit() was hit
    branch: str           # requested branch, or "default" when unspecified
    source_url: str       # repo URL with any credentials stripped, safe to log/echo


def _validate_and_redact(repo_url: str) -> tuple[str, str]:
    """Reject anything that isn't a plain http(s) URL and return
    (validated_url, credential-free URL safe for logs/echoing back to the user)."""
    candidate = (repo_url or "").strip()
    if any(ch in candidate for ch in ("\n", "\r", "\x00")):
        raise GitReadError("Invalid characters in repository URL.")

    parts = urlsplit(candidate)
    if parts.scheme not in ("https", "http"):
        raise GitReadError(
            "Only http(s) repository URLs are supported "
            "(e.g. https://github.com/org/repo.git). SSH and other git "
            "transports aren't accepted."
        )
    if not parts.hostname or not parts.path or parts.path == "/":
        raise GitReadError("That doesn't look like a valid repository URL.")

    redacted = urlunsplit((parts.scheme, parts.hostname, parts.path, "", ""))
    return candidate, redacted


def _authenticated_url(repo_url: str, token: str | None) -> str:
    """Inject a token as HTTP basic auth for a private repo. Works for GitHub,
    GitLab, and Bitbucket's standard 'token as username' clone-URL convention."""
    if not token:
        return repo_url
    parts = urlsplit(repo_url)
    netloc = f"x-access-token:{token}@{parts.hostname}"
    if parts.port:
        netloc += f":{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


def _looks_binary(raw: bytes) -> bool:
    return b"\x00" in raw[:_BINARY_SNIFF_BYTES]


def _redact(text: str, token: str | None) -> str:
    """Replace the access token (raw and URL-encoded) in git output with ***."""
    if not token:
        return text
    text = text.replace(token, "***")
    encoded = quote(token, safe="")
    if encoded != token:
        text = text.replace(encoded, "***")
    return text


def _run_git_clone(args: list[str], token: str | None) -> None:
    """Run `git clone` to completion in the calling thread, raising GitReadError on failure."""
    # Inherit the ambient environment (proxy/CA settings, PATH, etc.) and only
    # layer on GIT_TERMINAL_PROMPT — replacing the environment outright can
    # silently break outbound network access in proxied deployments.
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    extra = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}

    try:
        proc = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=env,
            **extra,
        )
    except FileNotFoundError as exc:
        raise GitReadError(
            "The `git` command isn't available in this environment — "
            "install git or add it to the deployment image."
        ) from exc
    except OSError as exc:
        logger.warning(
            "git_reader.clone.start_failed",
            error_type=type(exc).__name__,
            error=_redact(str(exc), token),
        )
        raise GitReadError(
            "Couldn't start `git` on the server. Check that git is installed and allowed to run."
        ) from exc

    try:
        _, stderr = proc.communicate(timeout=GIT_CLONE_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as exc:
        logger.warning("git_reader.clone.timeout", timeout_seconds=GIT_CLONE_TIMEOUT_SECONDS)
        proc.kill()
        try:
            proc.wait(timeout=_KILL_WAIT_SECONDS)
        except subprocess.TimeoutExpired:
            logger.warning("git_reader.clone.kill_timeout", pid=proc.pid)
        raise GitReadError(
            f"Cloning timed out after {GIT_CLONE_TIMEOUT_SECONDS}s — "
            "the repository may be too large, unreachable, or waiting on credentials."
        ) from exc

    if proc.returncode != 0:
        stderr_text = _redact(stderr.decode(errors="replace").strip(), token)
        logger.warning(
            "git_reader.clone.failed",
            returncode=proc.returncode,
            stderr=stderr_text[:_STDERR_LOG_CHARS],
        )
        raise GitReadError(
            "Could not clone that repository — check the URL, branch name, "
            "and access token (if it's private)."
        )


async def _git_clone(clone_url: str, dest: str, branch: str | None, token: str | None = None) -> None:
    """Shallow-clone `clone_url` into `dest` in a worker thread."""
    # A committed symlink is checked out as a plain file holding its target path, never as a link.
    args = ["git", "clone", "-c", "core.symlinks=false", "--depth", "1", "--single-branch"]
    if branch:
        args += ["--branch", branch]
    args += [clone_url, dest]

    logger.info("git_reader.clone.start", branch=branch or "default")
    await asyncio.to_thread(_run_git_clone, args, token)


def _is_text_candidate(path: Path) -> bool:
    return path.suffix.lower() in REPO_TEXT_EXTENSIONS or path.name in REPO_TEXT_FILENAMES


def _walk_repo(root: Path, max_total_chars: int) -> tuple[str, str, int, bool]:
    """Build the directory tree listing and the bounded text bundle."""
    tree_lines: list[str] = []
    content_parts: list[str] = []
    total_chars = 0
    file_count = 0
    truncated = False
    root_resolved = root.resolve()

    for path in sorted(root.rglob("*")):
        if path.is_symlink() or path.is_dir():
            continue
        try:
            path.resolve().relative_to(root_resolved)
        except ValueError:
            continue
        rel = path.relative_to(root)
        # Skip anything inside an excluded or dotted directory.
        if any(part in REPO_EXCLUDED_DIRS or part.startswith(".") for part in rel.parts[:-1]):
            continue
        if path.name.startswith("."):
            continue

        tree_lines.append(str(rel))

        if not _is_text_candidate(path):
            continue
        if file_count >= REPO_MAX_FILES or total_chars >= max_total_chars:
            truncated = True
            continue

        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if _looks_binary(raw):
            continue

        text = raw.decode("utf-8", errors="replace")
        if len(text) > REPO_MAX_FILE_CHARS:
            text = text[:REPO_MAX_FILE_CHARS] + "\n... [truncated — file exceeds per-file limit]"

        budget_left = max_total_chars - total_chars
        if len(text) > budget_left:
            text = text[:budget_left] + "\n... [truncated — total content budget reached]"
            truncated = True

        content_parts.append(f"=== {rel} ===\n{text}")
        total_chars += len(text)
        file_count += 1

    return "\n".join(tree_lines), "\n\n".join(content_parts), file_count, truncated


async def fetch_repo_content(
    repo_url: str,
    branch: str | None = None,
    token: str | None = None,
) -> RepoContent:
    """
    Shallow-clone `repo_url` and return a bounded text bundle (directory tree +
    source file excerpts) suitable for feeding into the same input pipeline
    uploaded documents use.

    Raises GitReadError with a user-safe message on any failure.
    """
    safe_url, redacted_url = _validate_and_redact(repo_url)
    clone_url = _authenticated_url(safe_url, token)

    with tempfile.TemporaryDirectory(prefix="repo_read_", ignore_cleanup_errors=True) as tmpdir:
        dest = os.path.join(tmpdir, "repo")
        await _git_clone(clone_url, dest, branch, token)

        tree, content, file_count, truncated = await asyncio.to_thread(_walk_repo, Path(dest), repo_char_limit())

        if file_count == 0:
            raise GitReadError(
                "Cloned the repository but found no readable source/text files in it."
            )

        logger.info(
            "git_reader.clone.done",
            repo_url=redacted_url,
            branch=branch or "default",
            files_read=file_count,
            total_chars=len(content),
            truncated=truncated,
        )
        return RepoContent(
            tree=tree,
            content=content,
            file_count=file_count,
            truncated=truncated,
            branch=branch or "default",
            source_url=redacted_url,
        )
