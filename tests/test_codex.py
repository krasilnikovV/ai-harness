import os

import pytest
from typer.testing import CliRunner

from ai_harness.cli import app


runner = CliRunner()
command = ["codex", "disable-plugins"]
reminder = "Close Codex CLI and JetBrains Air sessions before applying changes."
marketplaces = (
    "openai-curated-remote",
    "created-by-me-remote",
    "workspace-directory",
    "workspace-shared-with-me",
    "workspace-shared-with-me-private",
    "workspace-shared-with-me-unlisted",
)


@pytest.fixture
def home(tmp_path, monkeypatch):
    directory = tmp_path.resolve() / "home"
    monkeypatch.setenv("HOME", str(directory))
    monkeypatch.delenv("CODEX_HOME", raising=False)
    return directory


def snapshot(root):
    entries = {}
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if path.is_symlink():
            entries[relative] = ("link", os.readlink(path))
        elif path.is_dir():
            entries[relative] = ("directory", path.stat().st_mtime_ns)
        else:
            entries[relative] = ("file", path.read_bytes(), path.stat().st_mtime_ns)
    return entries


@pytest.mark.parametrize("override", [None, "", "absolute", "relative", "tilde"])
def test_preview_lists_only_remote_packages(home, tmp_path, monkeypatch, override):
    default_home = home / ".codex"
    codex_home = default_home
    if override in {"absolute", "relative", "tilde"}:
        codex_home = home / "custom-codex"
        monkeypatch.chdir(home.parent)
        values = {
            "absolute": str(codex_home),
            "relative": "home/custom-codex",
            "tilde": "~/custom-codex",
        }
        monkeypatch.setenv("CODEX_HOME", values[override])
        (default_home / "plugins/cache/openai-curated-remote/default-only").mkdir(parents=True)
    elif override == "":
        monkeypatch.setenv("CODEX_HOME", "")

    cache = codex_home / "plugins/cache"
    packages = [cache / marketplace / "sample" for marketplace in marketplaces]
    for package in packages:
        (package / "1.0.0").mkdir(parents=True)
    (packages[0] / "2.0.0").mkdir()
    (packages[0].parent / "metadata.json").write_text("{}")
    (cache / "unknown-marketplace/sample/1.0.0").mkdir(parents=True)
    (codex_home / "plugins/local/sample").mkdir(parents=True)
    (codex_home / "skills/standalone").mkdir(parents=True)
    outside = tmp_path.resolve() / "outside"
    outside.mkdir()
    (outside / "sentinel").write_text("keep")
    (packages[0].parent / "linked-package").symlink_to(outside, target_is_directory=True)
    (packages[0].parent / "dangling-package").symlink_to(outside / "missing")
    (packages[0] / "linked-content").symlink_to(outside, target_is_directory=True)
    config = codex_home / "config.toml"
    config.write_text('# Keep this comment\n[features]\napps = true\nplugins = true\n'
                      '[mcp_servers.example]\ncommand = "example"\n')
    before = snapshot(tmp_path)

    result = runner.invoke(app, [*command, "--dry-run"])

    assert result.exit_code == 0, result.stderr
    assert result.stderr == ""
    assert result.stdout.splitlines() == [
        f"Config: {config}",
        "[features]",
        "apps = false",
        "plugins = false",
        "Packages to remove:",
        *map(str, sorted(packages)),
        reminder,
    ]
    assert snapshot(tmp_path) == before


def test_preview_with_missing_codex_home(home):
    result = runner.invoke(app, [*command, "--dry-run"])

    assert result.exit_code == 0, result.stderr
    assert str(home / ".codex/config.toml") in result.stdout
    assert "No downloaded plugin packages to remove." in result.stdout
    assert not home.exists()


@pytest.mark.parametrize("relative", ["plugins", "plugins/cache", "plugins/cache/openai-curated-remote"])
@pytest.mark.parametrize("entry_type", ["symlink", "dangling symlink", "file"])
def test_preview_rejects_non_directory_cache_components(home, tmp_path, relative, entry_type):
    component = home / ".codex" / relative
    component.parent.mkdir(parents=True)
    outside = tmp_path.resolve() / "outside"
    if entry_type == "file":
        component.touch()
    else:
        if entry_type == "symlink":
            (outside / "sample").mkdir(parents=True)
        component.symlink_to(outside, target_is_directory=True)
    before = snapshot(tmp_path)

    result = runner.invoke(app, [*command, "--dry-run"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert str(component) in result.stderr
    assert snapshot(tmp_path) == before


def test_help_reminds_user_to_close_sessions(home):
    result = runner.invoke(app, [*command, "--help"])

    assert result.exit_code == 0
    assert "--dry-run" in result.stdout
    assert reminder in result.stdout


def test_apply_is_unavailable(home):
    result = runner.invoke(app, command)

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Only preview is available. Use --dry-run." in result.stderr
    assert not home.exists()
