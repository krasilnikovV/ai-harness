from pathlib import Path

import pytest
from rich.text import Text
from typer.testing import CliRunner

from ai_harness import cli
from ai_harness.skills import SkillSelection


runner = CliRunner()


def test_sync_help_lists_profile():
    result = runner.invoke(cli.app, ["skills", "sync", "--help"])
    assert result.exit_code == 0
    assert "--profile" in result.stdout
    assert "Install the Codex skills selected in a profile" in result.stdout


def test_sync_uses_bundled_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))

    def install(selection, home, *, dry_run, report):
        assert home == tmp_path
        assert dry_run
        upstream = {
            "skills/engineering/ask-matt": None,
            "skills/engineering/code-review": True,
            "skills/engineering/codebase-design": None,
            "skills/engineering/diagnosing-bugs": None,
            "skills/engineering/implement-spec": False,
            "skills/engineering/implement": None,
            "skills/engineering/improve-codebase-architecture": None,
            "skills/engineering/pr": None,
            "skills/engineering/prototype": None,
            "skills/engineering/research": None,
            "skills/engineering/retro": False,
            "skills/engineering/tdd": True,
            "skills/engineering/to-spec": False,
            "skills/engineering/to-tickets": False,
            "skills/engineering/triage": None,
            "skills/engineering/wayfinder": None,
            "skills/engineering/wizard": None,
            "skills/productivity/grill-me": False,
            "skills/productivity/grilling": True,
            "skills/productivity/handoff": False,
            "skills/productivity/teach": None,
            "skills/productivity/to-questionnaire": None,
            "skills/productivity/wait-what": None,
            "skills/productivity/writing-for-agents": True,
        }
        personal_repo = {
            "skills/backlog-refinement": False,
            "skills/domain-modeling": True,
            "skills/grill-with-docs": False,
            "skills/to-tickets-draft": False,
        }
        expected = [
            SkillSelection(
                "https://github.com/mattpocock/skills.git",
                path,
                "1fffdf0c54d934d4cde43044cdf7477ec5284dfd",
                implicit,
            )
            for path, implicit in upstream.items()
        ] + [
            SkillSelection(
                "https://github.com/krasilnikovV/skills.git",
                path,
                "110d80fd8f62b9bfc95f91ce15912f830ce232ed",
                implicit,
            )
            for path, implicit in personal_repo.items()
        ]
        assert len(selection) == len(expected) == 28
        assert {skill.path: skill for skill in selection} == {skill.path: skill for skill in expected}
        return []

    monkeypatch.setattr(cli, "sync_skills", install)
    result = runner.invoke(cli.app, ["skills", "sync", "--dry-run"])
    assert result.exit_code == 0, result.stderr


def test_sync_personal_profile_and_explicit_override(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    personal = tmp_path / ".config" / "ai-harness" / "profile.toml"
    personal.parent.mkdir(parents=True)
    personal.write_text("skills = []\n")
    explicit = tmp_path / "explicit.toml"
    url = "https://example.org/skills.git"
    explicit.write_text(f'[[skills]]\nurl = "{url}"\npath = "skills/demo"\n')
    selections = []

    def install(selection, home, *, dry_run, report):
        selections.append(selection)
        return []

    monkeypatch.setattr(cli, "sync_skills", install)
    assert runner.invoke(cli.app, ["skills", "sync"]).exit_code == 0
    assert runner.invoke(cli.app, ["skills", "sync", "--profile", str(explicit)]).exit_code == 0
    assert selections == [[], [SkillSelection(url, "skills/demo")]]


@pytest.mark.parametrize("broken_link", [False, True])
def test_sync_does_not_fall_back_from_broken_personal_profile(tmp_path, monkeypatch, broken_link):
    monkeypatch.setenv("HOME", str(tmp_path))
    personal = tmp_path / ".config" / "ai-harness" / "profile.toml"
    personal.parent.mkdir(parents=True)
    if broken_link:
        personal.symlink_to(tmp_path / "missing.toml")
    else:
        personal.write_text("[invalid")

    result = runner.invoke(cli.app, ["skills", "sync"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert str(personal) in result.stderr
    assert not (tmp_path / ".agents").exists()


@pytest.mark.parametrize("terminal", [False, True])
def test_invalid_profile_reports_error_on_stderr(tmp_path, terminal):
    profile = tmp_path / "profile.toml"
    profile.write_text("")
    result = runner.invoke(
        cli.app,
        ["skills", "sync", "--profile", str(profile)],
        env={"TTY_COMPATIBLE": "1" if terminal else "0"},
    )
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "The profile must contain at least one [[skills]] entry" in result.stderr
    if terminal:
        assert "Installation failed" in result.stderr
    else:
        assert result.stderr.startswith("ai-harness:")


@pytest.mark.parametrize("terminal", [False, True])
def test_sync_reports_verified_commit(tmp_path, monkeypatch, terminal):
    profile = tmp_path / "profile.toml"
    sha = "a" * 40
    url = "https://example.org/skills.git"
    profile.write_text(f'[[skills]]\nurl = "{url}"\npath = "skills/demo"\nsha = "{sha}"\n')
    destination = Path("/home") / ("workspace-" * 10) / "[demo]/.agents/skills/demo"
    monkeypatch.setenv("HOME", str(tmp_path))

    def install(selection, home, *, dry_run, report):
        assert selection == [SkillSelection(url, "skills/demo", sha)]
        assert home == tmp_path
        report.append(("install", destination, sha))
        return [(destination, sha)]

    monkeypatch.setattr(cli, "sync_skills", install)
    result = runner.invoke(
        cli.app,
        ["skills", "sync", "--profile", str(profile)],
        env={"TTY_COMPATIBLE": "1" if terminal else "0"},
    )
    assert result.exit_code == 0
    assert result.stderr == ""
    output = Text.from_ansi(result.stdout).plain
    assert "install:" in output
    assert str(destination) in output
    assert sha in output
