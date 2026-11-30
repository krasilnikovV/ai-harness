import os
import subprocess

import pytest
from typer.testing import CliRunner

from ai_harness import project
from ai_harness.cli import app


def git(directory, *args, check=True):
    return subprocess.run(
        ["git", "-C", str(directory), *args],
        capture_output=True,
        check=check,
        text=True,
    )


@pytest.fixture
def repo(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "--template=")
    monkeypatch.chdir(root)
    return root


def prepare():
    return CliRunner().invoke(app, ["project", "prepare"], env={"TTY_COMPATIBLE": "0"})


def test_prepare_from_subdirectory_keeps_private_context_out_of_main_index(repo, monkeypatch):
    (repo / "src").mkdir()
    (repo / "src/example.py").touch()
    monkeypatch.chdir(repo / "src")

    result = prepare()
    assert result.exit_code == 0, result.stderr
    assert result.stderr == ""
    private = repo / ".private"
    assert str(private) in result.stdout
    assert os.readlink(repo / "AGENTS.md") == ".private/AGENTS.md"
    instructions = (private / "AGENTS.md").read_text()
    for path in ("docs/architecture.md", "docs/specs", "docs/adr", "GLOSSARY.md", "tickets", "plans"):
        assert f".private/{path}" in instructions
        assert (private / path).exists()
    assert (private / "config/matt-pocock").is_dir()
    assert git(private, "rev-parse", "--show-toplevel").stdout.strip() == str(private.resolve())
    assert git(private, "rev-parse", "--verify", "HEAD", check=False).returncode != 0
    assert git(private, "remote").stdout == ""

    (private / "docs/specs/example.md").touch()
    ignored = git(repo, "check-ignore", "-v", ".private/docs/specs/example.md", "AGENTS.md").stdout
    assert ".git/info/exclude:1:/.private/" in ignored
    assert ".git/info/exclude:2:/AGENTS.md" in ignored
    git(repo, "add", "-A")
    assert git(repo, "ls-files").stdout.splitlines() == ["src/example.py"]
    assert git(repo, "diff", "--cached", "--name-only").stdout.splitlines() == ["src/example.py"]
    assert "docs/specs/example.md" in git(private, "ls-files", "--others", "--exclude-standard").stdout


def test_prepare_restores_missing_elements_and_preserves_existing_content(repo):
    exclude = repo / ".git/info/exclude"
    exclude.parent.mkdir()
    exclude.write_bytes(b"# kept\n/local-only")
    hook = repo / ".git/hooks/pre-commit"
    hook.parent.mkdir()
    hook.write_bytes(b"#!/bin/sh\nexit 0\n")
    hook.chmod(0o755)
    result = prepare()
    assert result.exit_code == 0, result.stderr

    private = repo / ".private"
    instructions = private / "AGENTS.md"
    instructions.write_text("# Edited instructions\n")
    first_exclude = exclude.read_bytes()
    assert first_exclude == b"# kept\n/local-only\n/.private/\n/AGENTS.md\n"
    (private / "plans").rmdir()
    result = prepare()
    assert result.exit_code == 0, result.stderr
    assert instructions.read_text() == "# Edited instructions\n"
    assert (private / "plans").is_dir()

    (private / "docs/architecture.md").write_text("# Edited architecture\n")
    instructions.unlink()
    (private / "tickets").rmdir()
    result = prepare()
    assert result.exit_code == 0, result.stderr
    assert (repo / "AGENTS.md").is_file()
    assert (private / "tickets").is_dir()
    assert (private / "docs/architecture.md").read_text() == "# Edited architecture\n"
    assert exclude.read_bytes() == first_exclude
    assert hook.read_bytes() == b"#!/bin/sh\nexit 0\n"
    assert hook.stat().st_mode & 0o777 == 0o755


@pytest.mark.parametrize("conflict", ["tracked", "file", "link", "tracked private"])
def test_prepare_rejects_conflicts_before_writing(repo, conflict):
    exclude = repo / ".git/info/exclude"
    exclude.parent.mkdir()
    exclude.write_bytes(b"# original\n")
    if conflict == "tracked private":
        (repo / ".private").mkdir()
        path = repo / ".private/tracked.md"
    else:
        path = repo / "AGENTS.md"
    if conflict == "link":
        path.symlink_to("missing.md")
    else:
        path.write_text("original\n")
    if conflict.startswith("tracked"):
        git(repo, "add", str(path))
    index = git(repo, "ls-files", "--stage").stdout

    result = prepare()

    assert result.exit_code == 1
    assert result.stdout == ""
    assert str(repo.resolve() / path.relative_to(repo)) in result.stderr
    assert exclude.read_bytes() == b"# original\n"
    assert git(repo, "ls-files", "--stage").stdout == index
    assert not (repo / ".private/.git").exists()
    if conflict == "link":
        assert os.readlink(path) == "missing.md"
    else:
        assert path.read_text() == "original\n"


def test_prepare_can_resume_after_write_failure(repo, monkeypatch):
    def fail_publish(source, path):
        assert "/.private/" in (repo / ".git/info/exclude").read_text()
        raise PermissionError(13, "simulated write failure", path)

    with monkeypatch.context() as failed:
        failed.setattr(project.os, "link", fail_publish)
        result = prepare()
    assert result.exit_code == 1
    assert result.stdout == ""
    assert str(repo / ".private/AGENTS.md") in result.stderr
    assert "simulated write failure" in result.stderr
    assert not (repo / ".private/AGENTS.md").exists()
    assert not (repo / "AGENTS.md").is_symlink()
    result = prepare()
    assert result.exit_code == 0, result.stderr
    assert (repo / "AGENTS.md").is_file()


def test_prepare_refuses_to_create_context_when_project_overrides_exclusion(repo):
    (repo / ".gitignore").write_text("!/.private/\n")

    result = prepare()

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Git did not apply the local exclusion" in result.stderr
    assert not (repo / ".private").exists()
    assert not (repo / "AGENTS.md").is_symlink()
