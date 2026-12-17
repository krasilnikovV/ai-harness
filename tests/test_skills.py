import os
import stat
import subprocess
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from ai_harness.skills import SkillSelection, SyncError, read_profile, sync_skill, sync_skills


SOURCE_URL = "https://example.org/skills.git"
SELECTED = "skills/selected"


def write_profile(profile, url=SOURCE_URL, path=SELECTED, sha="A" * 40):
    profile.write_text(f'[[skills]]\nurl = "{url}"\npath = "{path}"\nsha = "{sha}"\n')


@pytest.mark.parametrize(
    ("url", "path", "sha"),
    [
        ("file:///tmp/source", SELECTED, "a" * 40),
        ("https://token@example.org/skills.git", SELECTED, "a" * 40),
        (SOURCE_URL, "../selected", "a" * 40),
        (SOURCE_URL, SELECTED, "a" * 7),
    ],
)
def test_rejects_invalid_profile(tmp_path, url, path, sha):
    profile = tmp_path / "profile.toml"
    write_profile(profile, url, path, sha)
    with pytest.raises(SyncError):
        read_profile(profile)


def test_normalizes_full_sha(tmp_path):
    profile = tmp_path / "profile.toml"
    write_profile(profile)
    assert read_profile(profile) == [SkillSelection(SOURCE_URL, SELECTED, "a" * 40)]


def git(repo, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return subprocess.check_output(
        [
            "git", "-C", str(repo), "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.org", "-c", "commit.gpgsign=false", *args,
        ],
        env=env,
        stderr=subprocess.PIPE,
        text=True,
    ).strip()


def commit(repo):
    git(repo, "add", "--all")
    git(repo, "commit", "-m", "Fixture revision")
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def source(tmp_path):
    repo = tmp_path / "source"
    repo.mkdir()
    git(repo, "init", "--template=")
    selected = repo / SELECTED
    (selected / "assets").mkdir(parents=True)
    (selected / "scripts").mkdir()
    (selected / "agents").mkdir()
    (selected / "SKILL.md").write_text(
        "---\nname: selected\ndescription: Test skill.\n---\n\nPinned.\n"
    )
    (selected / "assets/template.bin").write_bytes(b"\x00\xff\r\n")
    (selected / ".hidden").write_text("A tracked dotfile.\n")
    (selected / ".gitattributes").write_text("assets/template.bin export-ignore\n")
    marker = selected / "scripts/marker.sh"
    marker.write_text('#!/bin/sh\nprintf "ran\\n" > "$HOME/marker"\n')
    marker.chmod(0o755)
    (selected / "agents/openai.yaml").write_text(
        "interface:\n  display_name: Fixture\npolicy:\n  allow_implicit_invocation: true\n"
    )
    other = repo / "skills/other"
    other.mkdir()
    (other / "SKILL.md").write_text("---\nname: other\ndescription: Other skill.\n---\n")
    return repo, commit(repo)


def selection(repo, sha, path=SELECTED):
    # The local transport exercises real Git without adding file URLs to the CLI.
    return SkillSelection(repo.as_uri(), path, sha)


def test_pinned_skill_is_reproducible_and_does_not_run_scripts(source, tmp_path, monkeypatch):
    repo, pinned = source
    (repo / SELECTED / "assets/template.bin").write_bytes(b"new branch tip")
    commit(repo)

    snapshots = []
    for home in (tmp_path / "home one", tmp_path / "nested/home two"):
        monkeypatch.setenv("HOME", str(home))
        installed, actual_sha = sync_skill(selection(repo, pinned), home)
        assert actual_sha == pinned
        assert list(installed.parent.iterdir()) == [installed]
        files = {
            str(file.relative_to(installed)): (file.read_bytes(), stat.S_IMODE(file.stat().st_mode))
            for file in installed.rglob("*")
            if file.is_file()
        }
        assert files.keys() == {
            "SKILL.md", "assets/template.bin", ".hidden", ".gitattributes",
            "scripts/marker.sh", "agents/openai.yaml",
        }
        assert files["assets/template.bin"] == (b"\x00\xff\r\n", 0o644)
        assert files["scripts/marker.sh"][1] == 0o755
        assert b"Pinned." in files["SKILL.md"][0]
        assert not (home / "marker").exists()
        metadata = YAML(typ="safe").load(files["agents/openai.yaml"][0])
        assert metadata["interface"]["display_name"] == "Fixture"
        assert metadata["policy"]["allow_implicit_invocation"] is True
        snapshots.append(files)

    assert snapshots[0] == snapshots[1]
    subprocess.run([str(installed / "scripts/marker.sh")], check=True)
    assert (home / "marker").read_text() == "ran\n"


def test_adds_metadata_when_absent(source, tmp_path):
    repo, _ = source
    (repo / SELECTED / "agents/openai.yaml").unlink()
    installed, _ = sync_skill(selection(repo, commit(repo)), tmp_path / "home")
    metadata = YAML(typ="safe").load((installed / "agents/openai.yaml").read_text())
    assert metadata == {"policy": {"allow_implicit_invocation": False}}


def test_profile_invocation_policy(tmp_path):
    profile = tmp_path / "profile.toml"
    write_profile(profile)
    with profile.open("a") as output:
        output.write("allow_implicit_invocation = true\n")
    assert read_profile(profile)[0].allow_implicit_invocation is True
    profile.write_text(profile.read_text().replace("= true", '= "true"'))
    with pytest.raises(SyncError, match="allow_implicit_invocation"):
        read_profile(profile)


def test_description_override_is_applied_to_installed_front_matter(source, tmp_path):
    repo, sha = source
    upstream = (repo / SELECTED / "SKILL.md").read_text()
    description = "README edits: use for changes within broader tasks too."
    selected = SkillSelection(repo.as_uri(), SELECTED, sha, description=description)
    installed, _ = sync_skill(selected, tmp_path / "home")
    _, front_matter, body = (installed / "SKILL.md").read_text().split("---\n", 2)
    assert YAML(typ="safe").load(front_matter)["description"] == description
    assert body == upstream.split("---\n", 2)[2]
    assert (repo / SELECTED / "SKILL.md").read_text() == upstream


def test_invocation_policy_switches_and_preserves_source(source, tmp_path):
    repo, sha = source
    home = tmp_path / "home"
    other = selection(repo, sha, "skills/other")
    def selected(value):
        return SkillSelection(repo.as_uri(), SELECTED, sha, value)

    for value, expected in [(None, True), (False, False), (True, True), (None, True)]:
        results = sync_skills([selected(value), other], home)
        metadata = YAML(typ="safe").load((results[0][0] / "agents/openai.yaml").read_text())
        other_metadata = YAML(typ="safe").load((results[1][0] / "agents/openai.yaml").read_text())
        assert metadata["policy"]["allow_implicit_invocation"] is expected
        assert metadata["interface"]["display_name"] == "Fixture"
        assert other_metadata["policy"]["allow_implicit_invocation"] is False
        assert (results[0][0] / "assets/template.bin").read_bytes() == b"\x00\xff\r\n"
        assert [item[1] for item in results] == [sha, sha]
        assert sync_skills([selected(value), other], home) == results
        assert len(list(results[0][0].parent.iterdir())) == 2


@pytest.mark.parametrize("missing", ["commit", "directory"])
def test_missing_source_leaves_no_installation(source, tmp_path, missing):
    repo, pinned = source
    home = tmp_path / "home"
    requested = (
        selection(repo, "f" * 40) if missing == "commit"
        else selection(repo, pinned, "skills/missing")
    )
    with pytest.raises(SyncError) as failure:
        sync_skill(requested, home)
    assert requested.sha in str(failure.value)
    assert requested.path in str(failure.value)
    assert not (home / ".agents" / "skills").exists()


def test_invalid_metadata_leaves_no_partial_skill(source, tmp_path):
    repo, _ = source
    home = tmp_path / "home"
    (repo / SELECTED / "agents/openai.yaml").write_text("policy: [\n")

    with pytest.raises(SyncError, match="Invalid YAML"):
        sync_skill(selection(repo, commit(repo)), home)

    assert list((home / ".agents").iterdir()) == []


def test_symlink_leaves_no_partial_skill(source, tmp_path):
    repo, _ = source
    home = tmp_path / "home"
    (repo / SELECTED / "outside").symlink_to("../other")

    with pytest.raises(SyncError, match="Unsupported Git entry"):
        sync_skill(selection(repo, commit(repo)), home)

    assert list((home / ".agents").iterdir()) == []


def test_occupied_path_is_replaced(source, tmp_path):
    repo, pinned = source
    home = tmp_path / "home"
    destination = home / ".agents" / "skills" / "selected"
    destination.mkdir(parents=True)
    existing = destination / "existing"
    existing.write_text("local")

    sync_skill(selection(repo, pinned), home)
    assert not existing.exists()
    assert (destination / "SKILL.md").exists()


def test_dangling_symlink_is_replaced(source, tmp_path):
    repo, pinned = source
    home = tmp_path / "home"
    destination = home / ".agents" / "skills" / "selected"
    destination.parent.mkdir(parents=True)
    destination.symlink_to("missing")

    sync_skill(selection(repo, pinned), home)
    assert destination.is_dir()
    assert not destination.is_symlink()


def test_multiple_skills_follow_head_and_roll_back(source, tmp_path):
    repo, first = source
    git(repo, "branch", "-m", "development")
    home = tmp_path / "home"
    pinned = selection(repo, first)
    floating = selection(repo, None, "skills/other")
    results = sync_skills([pinned, floating], home)
    assert [sha for _, sha in results] == [first, first]
    (repo / SELECTED / "assets/template.bin").write_bytes(b"updated")
    (repo / "skills/other/SKILL.md").write_text("---\nname: other\ndescription: Updated.\n---\n")
    second = commit(repo)
    results = sync_skills([pinned, floating], home)
    assert [sha for _, sha in results] == [first, second]
    assert (results[0][0] / "assets/template.bin").read_bytes() == b"\x00\xff\r\n"
    assert "Updated" in (results[1][0] / "SKILL.md").read_text()
    results = sync_skills([selection(repo, second), floating], home)
    assert (results[0][0] / "assets/template.bin").read_bytes() == b"updated"
    results = sync_skills([pinned, floating], home)
    assert (results[0][0] / "assets/template.bin").read_bytes() == b"\x00\xff\r\n"
    assert sync_skills([pinned, floating], home) == results
    assert len(list((home / ".agents/skills").iterdir())) == 2


def test_adopts_identical_legacy_installation(source, tmp_path):
    repo, sha = source
    home = tmp_path / "home"
    installed, _ = sync_skill(selection(repo, sha), home)
    (home / ".agents/.ai-harness-skills.json").unlink()
    assert sync_skill(selection(repo, sha), home)[0] == installed
    (repo / SELECTED / "assets/template.bin").write_bytes(b"new")
    updated = commit(repo)
    sync_skill(selection(repo, updated), home)
    assert (installed / "assets/template.bin").read_bytes() == b"new"


def test_failed_second_selection_preserves_first(source, tmp_path):
    repo, sha = source
    home = tmp_path / "home"
    installed, _ = sync_skill(selection(repo, sha), home)
    before = (installed / "assets/template.bin").read_bytes()
    (repo / SELECTED / "assets/template.bin").write_bytes(b"new")
    updated = commit(repo)
    with pytest.raises(SyncError):
        sync_skills([selection(repo, updated), selection(repo, updated, "missing")], home)
    assert (installed / "assets/template.bin").read_bytes() == before


def test_preview_and_apply_removal_and_manual_replacement(source, tmp_path):
    repo, sha = source
    home = tmp_path / "home"
    selected = selection(repo, sha)
    other = selection(repo, sha, "skills/other")
    installed, _ = sync_skill(selected, home)
    (installed / "SKILL.md").write_text("local change")
    manual = installed.parent / "other"
    manual.mkdir()
    (manual / "manual").write_text("manual data")
    unrelated = installed.parent / "unrelated"
    unrelated.mkdir()
    (unrelated / "keep").write_text("keep")
    state = home / ".agents/.ai-harness-skills.json"
    before = state.read_bytes()
    report = []
    sync_skills([other], home, dry_run=True, report=report)
    assert ("remove", installed, None) in report
    assert ("replace", manual, sha) in report
    assert ("local modified", installed / "SKILL.md", None) in report
    assert state.read_bytes() == before
    assert (installed / "SKILL.md").read_text() == "local change"
    assert (manual / "manual").read_text() == "manual data"
    sync_skills([other], home)
    assert not installed.exists()
    assert (manual / "SKILL.md").exists()
    assert (unrelated / "keep").read_text() == "keep"
    sync_skills([], home)
    assert not manual.exists()
    assert unrelated.exists()


def test_preview_on_new_home_creates_nothing(source, tmp_path):
    repo, sha = source
    home = tmp_path / "new-home"
    sync_skills([selection(repo, sha)], home, dry_run=True)
    assert not home.exists()


def test_apply_failure_restores_replaced_and_removed(source, tmp_path, monkeypatch):
    repo, sha = source
    home = tmp_path / "home"
    installed, _ = sync_skill(selection(repo, sha), home)
    manual = installed.parent / "other"
    manual.mkdir()
    (manual / "data").write_text("original")
    state = home / ".agents/.ai-harness-skills.json"
    before = state.read_bytes()
    def fail(*args):
        raise OSError("simulated failure")
    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError, match="simulated"):
        sync_skills([selection(repo, sha, "skills/other")], home)
    assert (installed / "SKILL.md").exists()
    assert (manual / "data").read_text() == "original"
    assert state.read_bytes() == before


def test_empty_profile(tmp_path):
    profile = tmp_path / "profile.toml"
    profile.write_text("skills = []\n")
    assert read_profile(profile) == []


def test_cli_preview_and_apply(source, tmp_path, monkeypatch):
    from typer.testing import CliRunner
    from ai_harness import cli

    repo, sha = source
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    selected = selection(repo, sha)
    other = selection(repo, sha, "skills/other")
    installed, _ = sync_skill(selected, home)
    (installed / "SKILL.md").write_text("changed")
    manual = installed.parent / "other"
    manual.mkdir()
    (manual / "local").write_text("manual")
    monkeypatch.setattr(cli, "read_profile", lambda path: [other])
    runner = CliRunner()
    args = ["skills", "sync", "--profile", str(tmp_path / "profile")]
    preview = runner.invoke(cli.app, [*args, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    assert f"replace: {manual}" in preview.stdout
    assert f"remove: {installed}" in preview.stdout
    assert f"local modified: {installed / 'SKILL.md'}" in preview.stdout
    assert (manual / "local").exists()
    assert (installed / "SKILL.md").read_text() == "changed"
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 0, result.output
    assert not installed.exists()
    assert (manual / "SKILL.md").exists()


def test_replacing_symlink_preserves_target(source, tmp_path):
    repo, sha = source
    home = tmp_path / "home"
    target = tmp_path / "target"
    target.mkdir()
    (target / "data").write_text("keep")
    destination = home / ".agents/skills/selected"
    destination.parent.mkdir(parents=True)
    destination.symlink_to(target)
    sync_skill(selection(repo, sha), home)
    assert not destination.is_symlink()
    assert (target / "data").read_text() == "keep"


def test_legacy_state_reports_missing_baseline(source, tmp_path):
    import json

    repo, sha = source
    home = tmp_path / "home"
    installed, _ = sync_skill(selection(repo, sha), home)
    state_path = home / ".agents/.ai-harness-skills.json"
    state = json.loads(state_path.read_text())
    del state["selected"]["snapshot"]
    state_path.write_text(json.dumps(state))
    report = []
    sync_skills([], home, dry_run=True, report=report)
    assert ("baseline unavailable", installed, None) in report
    sync_skill(selection(repo, sha), home)
    assert "snapshot" in json.loads(state_path.read_text())["selected"]


@pytest.mark.parametrize("failure", ["repository", "commit", "directory"])
def test_cli_source_failure_preserves_set_and_retry(source, tmp_path, monkeypatch, failure):
    from typer.testing import CliRunner
    from ai_harness import cli, skills as skills_module

    repo, initial = source
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    url = "https://example.org/skills.git"
    broken_url = "https://example.org/broken.git"
    initial_selections = [selection(repo, initial), selection(repo, initial, "skills/other")]
    sync_skills(initial_selections, home)
    installed = home / ".agents/skills"
    manual = installed / "manual"
    manual.mkdir()
    (manual / "original").write_text("manual content")

    (repo / SELECTED / "assets/template.bin").write_bytes(b"updated")
    new = repo / "skills/manual"
    new.mkdir()
    (new / "SKILL.md").write_text("---\nname: manual\ndescription: Replacement.\n---\n")
    missing = repo / "skills/recovered"
    missing.mkdir()
    (missing / "SKILL.md").write_text("---\nname: recovered\ndescription: Recovered.\n---\n")
    recovered_sha = commit(repo)
    git(repo, "reset", "--hard", initial)
    # Keep the recovery commit outside the published repository until needed.
    (repo / SELECTED / "assets/template.bin").write_bytes(b"updated")
    new.mkdir()
    (new / "SKILL.md").write_text("---\nname: manual\ndescription: Replacement.\n---\n")
    updated_sha = commit(repo)
    git(repo, "branch", "recovery", recovered_sha)

    requested = recovered_sha if failure == "commit" else None
    profile = tmp_path / "profile.toml"
    profile.write_text(
        f'[[skills]]\nurl = "{url}"\npath = "{SELECTED}"\nsha = "{updated_sha}"\n'
        f'[[skills]]\nurl = "{url}"\npath = "skills/manual"\nsha = "{updated_sha}"\n'
        f'[[skills]]\nurl = "{broken_url}"\npath = "skills/recovered"\n'
        + (f'sha = "{requested}"\n' if requested else "")
    )
    published = tmp_path / "published.git"
    subprocess.run(["git", "clone", "--bare", str(repo), str(published)], check=True, capture_output=True)
    git(published, "branch", "-D", "recovery")
    git(published, "reflog", "expire", "--expire=now", "--all")
    git(published, "gc", "--prune=now")
    available = failure != "repository"
    original_git = skills_module._git

    def local_git(repository, env, *args):
        if args[0] == "fetch":
            args = list(args)
            source_index = args.index("--") + 1
            source_url = args[source_index]
            target = repo if source_url == url else published
            if source_url == broken_url and not available:
                target = tmp_path / "unavailable.git"
            args[source_index] = target.as_uri()
            env = dict(env, GIT_ALLOW_PROTOCOL="file")
        return original_git(repository, env, *args)

    monkeypatch.setattr(skills_module, "_git", local_git)
    state = home / ".agents/.ai-harness-skills.json"
    before_state = state.read_bytes()
    before_skills = skills_module._snapshot(installed)
    runner = CliRunner()
    args = ["skills", "sync", "--profile", str(profile)]
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert broken_url in result.stderr
    assert (requested or "HEAD") in result.stderr
    assert "skills/recovered" in result.stderr
    assert "fatal:" in result.stderr
    assert skills_module._snapshot(installed) == before_skills
    assert state.read_bytes() == before_state

    available = True
    git(published, "fetch", str(repo), "recovery:refs/heads/recovery")
    git(published, "update-ref", "refs/heads/" + git(published, "symbolic-ref", "--short", "HEAD"), recovered_sha)
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 0, result.output
    assert (installed / "selected/assets/template.bin").read_bytes() == b"updated"
    assert not (installed / "other").exists()
    assert (manual / "SKILL.md").exists()
    assert not (manual / "original").exists()
    assert (installed / "recovered/SKILL.md").exists()
    import json
    state_data = json.loads(state.read_text())
    assert set(state_data) == {"selected", "manual", "recovered"}
    assert state_data["selected"]["sha"] == updated_sha
    assert state_data["manual"]["sha"] == updated_sha
    assert state_data["recovered"]["sha"] == recovered_sha
