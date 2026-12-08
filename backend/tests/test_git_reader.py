"""Tests for starting git clone in a worker thread: arguments, timeout, start errors, redaction, cleanup."""
import asyncio
import os
import shutil
import subprocess
import sys

import pytest
from structlog.testing import capture_logs

from app.core.constants import GIT_CLONE_TIMEOUT_SECONDS
from app.services import git_reader
from app.services.git_reader import GitReadError

URL = "https://example.com/org/repo.git"
DEST = "/tmp/dest"
TOKEN = "ghp_SECRETVALUE/xyz+1"
CREATE_NO_WINDOW = 0x08000000


class FakeProc:
    """Stand-in for subprocess.Popen; records calls and plays back a result."""

    def __init__(self, returncode=0, stderr=b"", timeout=False):
        self.returncode = returncode
        self.pid = 4242
        self._stderr = stderr
        self._timeout = timeout
        self.communicate_calls: list = []
        self.killed = False

    def communicate(self, timeout=None):
        self.communicate_calls.append(timeout)
        if self._timeout:
            raise subprocess.TimeoutExpired("git", timeout)
        return None, self._stderr

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return self.returncode


def stub_popen(monkeypatch, proc=None, error=None) -> list:
    """Replace subprocess.Popen; returns the list of (args, kwargs) it was called with."""
    calls: list = []

    def popen(args, **kwargs):
        calls.append((args, kwargs))
        if error:
            raise error
        return proc or FakeProc()

    monkeypatch.setattr(subprocess, "Popen", popen)
    return calls


@pytest.mark.parametrize("platform", ["win32", "linux"])
async def test_clone_runs_git_in_a_thread_with_exact_arguments(monkeypatch, platform):
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", CREATE_NO_WINDOW, raising=False)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", None)
    calls = stub_popen(monkeypatch)

    await git_reader._git_clone(URL, DEST, "main")
    await git_reader._git_clone(URL, DEST, None)

    base = ["git", "clone", "-c", "core.symlinks=false", "--depth", "1", "--single-branch"]
    assert calls[0][0] == base + ["--branch", "main", URL, DEST]
    assert calls[1][0] == base + [URL, DEST]
    kwargs = calls[0][1]
    assert kwargs["env"] == {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    assert not kwargs.get("shell")
    if platform == "win32":
        assert kwargs["creationflags"] == CREATE_NO_WINDOW
    else:
        assert "creationflags" not in kwargs


async def test_timeout_kills_git_without_waiting_on_the_pipe(monkeypatch):
    proc = FakeProc(timeout=True)
    stub_popen(monkeypatch, proc)

    with capture_logs() as logs, pytest.raises(GitReadError) as err:
        await git_reader._git_clone(URL, DEST, None)

    assert str(err.value).startswith(f"Cloning timed out after {GIT_CLONE_TIMEOUT_SECONDS}s")
    assert proc.killed
    assert proc.communicate_calls == [GIT_CLONE_TIMEOUT_SECONDS]
    assert any(log["event"] == "git_reader.clone.timeout" for log in logs)


async def test_start_errors_become_user_messages(monkeypatch):
    stub_popen(monkeypatch, error=FileNotFoundError("git"))
    with pytest.raises(GitReadError) as err:
        await git_reader._git_clone(URL, DEST, None)
    assert "isn't available in this environment" in str(err.value)

    stub_popen(monkeypatch, error=PermissionError("Access is denied"))
    with capture_logs() as logs, pytest.raises(GitReadError) as err:
        await git_reader._git_clone(URL, DEST, None)
    assert str(err.value).startswith("Couldn't start `git` on the server.")
    failed = [log for log in logs if log["event"] == "git_reader.clone.start_failed"]
    assert failed and failed[0]["error_type"] == "PermissionError"


async def test_failed_clone_log_never_contains_the_token(monkeypatch):
    encoded = git_reader.quote(TOKEN, safe="")
    # The raw token straddles the 500-char cut, so cutting before redacting would leak part of it.
    stderr = f"fatal: {encoded}\n".ljust(495, ".") + f"{TOKEN}@example.com/org/repo.git"
    start = stderr.index(TOKEN)
    assert start < 500 < start + len(TOKEN)
    stub_popen(monkeypatch, FakeProc(returncode=128, stderr=stderr.encode()))

    with capture_logs() as logs, pytest.raises(GitReadError) as err:
        await git_reader._git_clone(URL, DEST, None, TOKEN)

    assert str(err.value).startswith("Could not clone that repository")
    logged = next(log for log in logs if log["event"] == "git_reader.clone.failed")["stderr"]
    assert "***" in logged
    assert "ghp_" not in logged and "SECRET" not in logged


async def test_cancelled_clone_ignores_locked_temp_folder(monkeypatch):
    started = asyncio.Event()
    temp_dirs: list[str] = []
    real_unlink = os.unlink

    async def hanging_clone(_url, dest, _branch, _token=None):
        os.makedirs(dest)
        with open(os.path.join(dest, "locked.pack"), "w") as fh:
            fh.write("x")
        temp_dirs.append(os.path.dirname(dest))
        started.set()
        await asyncio.Event().wait()

    def locked_unlink(path, *args, **kwargs):
        if str(path).endswith("locked.pack"):
            raise PermissionError("file in use")
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(git_reader, "_git_clone", hanging_clone)
    monkeypatch.setattr(os, "unlink", locked_unlink)

    task = asyncio.create_task(git_reader.fetch_repo_content(URL))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    monkeypatch.undo()
    shutil.rmtree(temp_dirs[0], ignore_errors=True)
