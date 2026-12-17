import os
import subprocess

import pytest
from typer.testing import CliRunner

from ai_harness import project
from ai_harness.cli import app


SETTINGS = ("issue-tracker.md", "domain.md", "triage-labels.md", "backlog.md")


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
    instructions = (repo / "AGENTS.md").read_text()
    assert (
        "Do not change any files when answering a question or carrying out a research request."
        in instructions
    )
    for path in (
        "docs/product.md", "docs/roadmap.md", "docs/architecture.md", "docs/adr",
        "GLOSSARY.md", "docs/CODING_STANDARDS.md",
    ):
        assert f".private/{path}" in instructions
    paths = sorted(
        str(path.relative_to(private))
        for path in private.rglob("*")
        if ".git" not in path.relative_to(private).parts
    )
    assert paths == [
        "AGENTS.md", "docs", "docs/agents",
        *(f"docs/agents/{name}" for name in sorted(SETTINGS)),
    ]
    assert instructions.count("## Agent skills") == 1
    config = private / "docs/agents"
    for name in SETTINGS:
        assert f"`.private/docs/agents/{name}`" in instructions
    assert ".private/docs/backlog.md" in (config / "backlog.md").read_text()
    tracker = (config / "issue-tracker.md").read_text()
    for convention in (
        ".private/.scratch/<feature>/spec.md",
        "design.md",
        ".private/.scratch/<feature>/issues/<NN>-<slug>.md",
        "../spec.md",
        ".private/.scratch/<feature>/plans/<NN>-<slug>.md",
        ".private/.scratch/<effort>/map.md",
        ".private/docs/agents/triage-labels.md",
        "Wayfinding operations",
        "Blocked by",
        "Status",
    ):
        assert convention in tracker
    domain = (config / "domain.md").read_text()
    assert ".private/GLOSSARY.md" in domain
    assert ".private/docs/adr/" in domain
    assert "YYYYMMDDTHHMMSSZ-<decision-slug>.md" in domain
    labels = (config / "triage-labels.md").read_text()
    for role in ("needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix"):
        assert f"| {role} | {role} |" in labels
    assert git(private, "rev-parse", "--show-toplevel").stdout.strip() == str(private.resolve())
    assert git(private, "rev-parse", "--verify", "HEAD", check=False).returncode != 0
    assert git(private, "remote").stdout == ""

    spec = private / ".scratch/example/spec.md"
    spec.parent.mkdir(parents=True)
    spec.touch()
    ignored = git(repo, "check-ignore", "-v", ".private/.scratch/example/spec.md", "AGENTS.md").stdout
    assert ".git/info/exclude:1:/.private/" in ignored
    assert ".git/info/exclude:2:/AGENTS.md" in ignored
    git(repo, "add", "-A")
    assert git(repo, "ls-files").stdout.splitlines() == ["src/example.py"]
    assert git(repo, "diff", "--cached", "--name-only").stdout.splitlines() == ["src/example.py"]
    private_files = git(private, "ls-files", "--others", "--exclude-standard").stdout.splitlines()
    assert ".scratch/example/spec.md" in private_files
    assert all(f"docs/agents/{name}" in private_files for name in SETTINGS)


def test_prepare_repairs_git_setup_and_preserves_existing_content(repo):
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
    exclude.write_bytes(b"# kept\n/local-only")
    (repo / "AGENTS.md").unlink()
    labels = private / "docs/agents/triage-labels.md"
    labels.unlink()
    architecture = private / "docs/architecture.md"
    architecture.write_text("# Edited architecture\n")
    result = prepare()
    assert result.exit_code == 0, result.stderr
    assert result.stderr == ""
    assert os.readlink(repo / "AGENTS.md") == ".private/AGENTS.md"
    assert instructions.read_text() == "# Edited instructions\n"
    assert not labels.exists()
    assert architecture.read_text() == "# Edited architecture\n"
    assert exclude.read_bytes() == first_exclude
    assert hook.read_bytes() == b"#!/bin/sh\nexit 0\n"
    assert hook.stat().st_mode & 0o777 == 0o755

    paths = (exclude, instructions, repo / "AGENTS.md")
    mtimes = [path.lstat().st_mtime_ns for path in paths]
    result = prepare()
    assert result.exit_code == 0, result.stderr
    assert result.stderr == ""
    assert [path.lstat().st_mtime_ns for path in paths] == mtimes


def test_prepare_preserves_existing_project_with_legacy_settings(repo):
    private = repo / ".private"
    instructions = private / "AGENTS.md"
    custom = (
        b"# Edited instructions\r\n\r\n## Agent skills\r\n\r\n"
        b"### Issue tracker\r\n\r\n[Tracker](.private/config/matt-pocock/issue-tracker.md)\r\n"
        b"\r\n## Other section\r\n\r\nSee `.private/config/matt-pocock/domain.md`.\r\n"
    )
    config = private / "config/matt-pocock"
    config.mkdir(parents=True)
    instructions.write_bytes(custom)
    tracker = config / "issue-tracker.md"
    tracker.write_text("# External tracker\n\nUse the team's private tracker.\n")
    backlog = private / "config/backlog.md"
    custom_backlog = b"# Backlog\n\nUse issues with the epic label in the team's tracker.\n"
    backlog.write_bytes(custom_backlog)
    result = prepare()

    assert result.exit_code == 0, result.stderr
    assert "Prepared private context" in result.stdout
    assert result.stderr == ""
    assert git(private, "rev-parse", "--show-toplevel").stdout.strip() == str(private.resolve())
    assert os.readlink(repo / "AGENTS.md") == ".private/AGENTS.md"
    assert instructions.read_bytes() == custom
    assert tracker.read_text() == "# External tracker\n\nUse the team's private tracker.\n"
    assert backlog.read_bytes() == custom_backlog
    assert not (private / "docs").exists()
    assert sorted(path.name for path in config.iterdir()) == ["issue-tracker.md"]


@pytest.mark.parametrize("conflict", ["tracked", "file", "link", "tracked private", "config"])
def test_prepare_rejects_conflicts_before_writing(repo, conflict):
    exclude = repo / ".git/info/exclude"
    exclude.parent.mkdir()
    exclude.write_bytes(b"# original\n")
    if conflict == "tracked private":
        (repo / ".private").mkdir()
        path = repo / ".private/tracked.md"
    elif conflict == "config":
        path = repo / ".private/docs/agents/domain.md"
        path.mkdir(parents=True)
    else:
        path = repo / "AGENTS.md"
    if conflict == "link":
        path.symlink_to("missing.md")
    elif conflict != "config":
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
    elif conflict == "config":
        assert path.is_dir()
    else:
        assert path.read_text() == "original\n"


def test_prepare_can_resume_after_write_failure(repo, monkeypatch):
    private = repo / ".private"
    config = private / "docs/agents"
    original_publish = os.link

    def fail_publish(source, path):
        if path.name == "domain.md":
            assert "/.private/" in (repo / ".git/info/exclude").read_text()
            raise PermissionError(13, "simulated write failure", path)
        original_publish(source, path)

    with monkeypatch.context() as failed:
        failed.setattr(project.os, "link", fail_publish)
        result = prepare()
    assert result.exit_code == 1
    assert result.stdout == ""
    assert str(config / "domain.md") in result.stderr
    assert "simulated write failure" in result.stderr
    assert not (private / "AGENTS.md").exists()
    assert not (repo / "AGENTS.md").is_symlink()
    tracker = config / "issue-tracker.md"
    tracker.write_text("# Use the team's private tracker\n")

    result = prepare()

    assert result.exit_code == 0, result.stderr
    assert (repo / "AGENTS.md").is_file()
    assert tracker.read_text() == "# Use the team's private tracker\n"
    assert all((config / name).is_file() for name in SETTINGS)


def test_prepare_refuses_to_create_context_when_project_overrides_exclusion(repo):
    (repo / ".gitignore").write_text("!/.private/\n")

    result = prepare()

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Git did not apply the local exclusion" in result.stderr
    assert not (repo / ".private").exists()
    assert not (repo / "AGENTS.md").is_symlink()
