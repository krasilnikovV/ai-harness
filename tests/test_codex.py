import os
import stat
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

import ai_harness.cli as cli
import ai_harness.codex as codex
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


def test_apply_creates_missing_config(home):
    result = runner.invoke(app, command)

    assert result.exit_code == 0, result.stderr
    config = home / ".codex/config.toml"
    assert tomllib.loads(config.read_text()) == {"features": {"apps": False, "plugins": False}}
    assert "Removed downloaded plugin packages: 0" in result.stdout


@pytest.mark.parametrize("override", [False, True])
def test_apply_updates_config_and_only_removes_planned_packages(home, tmp_path, monkeypatch, override):
    codex_home = home / ".codex"
    if override:
        codex_home = home / "custom-codex"
        monkeypatch.setenv("CODEX_HOME", str(codex_home))
    cache = codex_home / "plugins/cache"
    packages = [cache / marketplace / "sample" for marketplace in marketplaces]
    for package in packages:
        (package / "1.0.0").mkdir(parents=True)
    config = codex_home / "config.toml"
    original = (
        '# Config comment\n[features]\napps = true # Apps comment\n'
        'plugins = true # Plugins comment\nother = true\n\n'
        '[mcp_servers.example]\ncommand = "example" # MCP comment\n'
    )
    config.write_text(original)
    config.chmod(0o640)
    outside = tmp_path / "outside"
    preserved = [
        cache / "unknown-marketplace/sample/1.0.0/file",
        packages[0].parent / "metadata.json",
        codex_home / "plugins/local/sample/plugin.json",
        codex_home / "skills/standalone/SKILL.md",
        codex_home / "history.jsonl",
        codex_home / "auth.json",
        outside / "sentinel",
    ]
    if override:
        preserved.append(home / ".codex/config.toml")
    for file in preserved:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("keep")
    linked_package = packages[0].parent / "linked-package"
    linked_package.symlink_to(outside, target_is_directory=True)
    (packages[0] / "linked-content").symlink_to(outside, target_is_directory=True)
    before = {file: file.stat().st_mtime_ns for file in preserved}

    result = runner.invoke(app, command)

    assert result.exit_code == 0, result.stderr
    assert f"Removed downloaded plugin packages: {len(packages)}" in result.stdout
    assert config.read_text() == original.replace("apps = true", "apps = false").replace(
        "plugins = true", "plugins = false"
    )
    assert stat.S_IMODE(config.stat().st_mode) == 0o640
    assert all(not package.exists() for package in packages)
    assert linked_package.is_symlink()
    assert {file: file.stat().st_mtime_ns for file in preserved} == before
    assert all(file.read_text() == "keep" for file in preserved)


@pytest.mark.parametrize("original", [
    "# Existing config\nmodel = 'example'\n",
    "features = { other = true } # Inline features\n",
    "features.other = true # Dotted features\n",
    "[features.nested]\nother = true\n[other]\nkey = true\n[features]\napps = true\n",
])
def test_apply_adds_flags_to_existing_toml(home, original):
    config = home / ".codex/config.toml"
    config.parent.mkdir(parents=True)
    config.write_text(original)

    result = runner.invoke(app, command)

    assert result.exit_code == 0, result.stderr
    expected = tomllib.loads(original)
    expected.setdefault("features", {}).update(apps=False, plugins=False)
    updated = config.read_text()
    assert tomllib.loads(updated) == expected
    for line in original.splitlines():
        if "#" in line:
            assert "#" + line.split("#", 1)[1] in updated


def test_apply_preserves_config_symlink_and_updates_target(home):
    target = home / "config.toml"
    config = home / ".codex/config.toml"
    config.parent.mkdir(parents=True)
    target.write_text("[features]\napps = true\n")
    config.symlink_to("../config.toml")

    result = runner.invoke(app, command)

    assert result.exit_code == 0, result.stderr
    assert os.readlink(config) == "../config.toml"
    assert tomllib.loads(target.read_text()) == {"features": {"apps": False, "plugins": False}}


@pytest.mark.parametrize(("failure", "message"), [
    ("read", "cannot read config"),
    ("toml", "config.toml"),
    ("features", "features must be a TOML table"),
    ("write", "cannot replace config"),
    ("dangling", "config.toml"),
])
def test_apply_config_error_leaves_cache_untouched(home, monkeypatch, failure, message):
    config = home / ".codex/config.toml"
    package = config.parent / "plugins/cache/openai-curated-remote/sample"
    package.mkdir(parents=True)
    if failure == "dangling":
        config.symlink_to("missing.toml")
    else:
        config.write_text({
            "toml": "[features",
            "features": "features = true\n",
        }.get(failure, "[features]\napps = true\n"))
    before = snapshot(home)

    with monkeypatch.context() as patches:
        if failure == "read":
            def fail_read(path):
                raise PermissionError("cannot read config")

            patches.setattr(Path, "read_bytes", fail_read)
        if failure == "write":
            def fail_replace(source, destination):
                assert source.parent == destination.parent == config.parent
                assert tomllib.loads(source.read_text())["features"] == {"apps": False, "plugins": False}
                raise PermissionError("cannot replace config")

            patches.setattr(codex.os, "replace", fail_replace)
        result = runner.invoke(app, command)

    assert result.exit_code == 1
    assert result.stdout == ""
    assert str(config) in result.stderr
    assert message in result.stderr
    after = snapshot(home)
    if failure == "write":
        # Creating and unlinking the temporary file changes the directory mtime.
        config_directory = config.parent.relative_to(home)
        del before[config_directory], after[config_directory]
    assert after == before


def test_apply_retries_partial_cleanup_without_rewriting_config(home, monkeypatch):
    config = home / ".codex/config.toml"
    marketplace = config.parent / "plugins/cache/openai-curated-remote"
    first, second = marketplace / "first", marketplace / "second"
    for package in (first, second):
        package.mkdir(parents=True)
    config.write_text("[features]\napps = true\nplugins = true\n")
    remove = codex.shutil.rmtree

    def fail_second(path, *, dir_fd):
        assert tomllib.loads(config.read_text())["features"] == {"apps": False, "plugins": False}
        if path == second.name:
            raise PermissionError("cannot remove package")
        remove(path, dir_fd=dir_fd)

    with monkeypatch.context() as patches:
        patches.setattr(codex.shutil, "rmtree", fail_second)
        failed = runner.invoke(app, command)

    assert failed.exit_code == 1
    assert str(second) in failed.stderr
    assert "cannot remove package" in failed.stderr
    assert not first.exists()
    assert second.is_dir()
    config_state = config.stat()

    retried = runner.invoke(app, command)

    assert retried.exit_code == 0, retried.stderr
    assert "Removed downloaded plugin packages: 1" in retried.stdout
    assert not second.exists()
    assert config.stat().st_ino == config_state.st_ino
    assert config.stat().st_mtime_ns == config_state.st_mtime_ns
    before = snapshot(home)

    repeated = runner.invoke(app, command)

    assert repeated.exit_code == 0, repeated.stderr
    assert "Removed downloaded plugin packages: 0" in repeated.stdout
    assert snapshot(home) == before


@pytest.mark.parametrize("component", [
    "plugins",
    "plugins/cache",
    "plugins/cache/openai-curated-remote",
    "plugins/cache/openai-curated-remote/sample",
])
def test_apply_rejects_symlink_substituted_after_planning(home, tmp_path, monkeypatch, component):
    codex_home = home / ".codex"
    package = codex_home / "plugins/cache/openai-curated-remote/sample"
    package.mkdir(parents=True)
    switched = codex_home / component
    outside = tmp_path.resolve() / "outside"
    sentinel = outside / package.relative_to(switched) / "keep"
    sentinel.parent.mkdir(parents=True)
    sentinel.write_text("keep")
    before = snapshot(outside)

    def plan_then_swap(home, override):
        plan = codex.plan_disable_plugins(home, override)
        switched.rename(switched.with_name("original"))
        switched.symlink_to(outside, target_is_directory=True)
        return plan

    monkeypatch.setattr(cli, "plan_disable_plugins", plan_then_swap)

    result = runner.invoke(app, command)

    assert result.exit_code == 1
    assert str(package) in result.stderr
    assert snapshot(outside) == before
