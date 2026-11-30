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


def test_sync_requires_profile():
    result = runner.invoke(cli.app, ["skills", "sync"])
    assert result.exit_code == 2
    assert "Missing option" in result.stderr
    assert "--profile" in result.stderr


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

    def install(selection, home):
        assert selection == [SkillSelection(url, "skills/demo", sha)]
        assert home == tmp_path
        return [(destination, sha)]

    monkeypatch.setattr(cli, "sync_skills", install)
    result = runner.invoke(
        cli.app,
        ["skills", "sync", "--profile", str(profile)],
        env={"TTY_COMPATIBLE": "1" if terminal else "0"},
    )
    assert result.exit_code == 0
    assert result.stderr == ""
    if terminal:
        output = Text.from_ansi(result.stdout).plain
        assert "Codex skill installed" in output
        path_rows = output.split("│ Path", 1)[1].split("│ Commit", 1)[0]
        assert "".join(row.strip(" │") for row in path_rows.splitlines()) == str(destination)
        assert sha in output
    else:
        assert result.stdout == f"Installed demo at {destination} (commit {sha})\n"
