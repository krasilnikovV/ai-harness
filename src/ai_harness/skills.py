import fcntl
import hashlib
import json
import shutil
import os
import re
import subprocess
import tempfile
import tomllib
from collections.abc import MutableMapping
from copy import copy
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable
from io import StringIO
from pathlib import Path
from urllib.parse import urlsplit

from ruamel.yaml import YAML, YAMLError


class SyncError(Exception):
    pass


@dataclass(frozen=True)
class SkillSelection:
    url: str
    path: str
    sha: str | None = None
    allow_implicit_invocation: bool | None = None
    description: str | None = None


def select_profile(explicit: Path | None, home: Path) -> Traversable:
    if explicit is not None:
        return explicit
    personal = home / ".config" / "ai-harness" / "profile.toml"
    try:
        personal.lstat()
    except FileNotFoundError:
        return files("ai_harness").joinpath("starter.toml")
    return personal


def read_profile(path: Traversable) -> list[SkillSelection]:
    try:
        with path.open("rb") as profile:
            data = tomllib.load(profile)
    except ValueError as error:
        raise SyncError(f"Invalid TOML profile: {path}") from error

    entries = data.get("skills")
    if not isinstance(entries, list):
        raise SyncError("The profile must contain at least one [[skills]] entry")
    selections = []
    for entry in entries:
        if (not isinstance(entry, dict) or not {"url", "path"} <= entry.keys()
                or entry.keys() - {"url", "path", "sha", "allow_implicit_invocation", "description"}
                or not all(isinstance(entry[key], str) for key in ("url", "path", "sha") if key in entry)):
            raise SyncError("The skill entry must contain string fields url, path and optional sha")
        if "allow_implicit_invocation" in entry and not isinstance(entry["allow_implicit_invocation"], bool):
            raise SyncError("allow_implicit_invocation must be a boolean")
        if "description" in entry and (
            not isinstance(entry["description"], str) or not entry["description"].strip()
        ):
            raise SyncError("description must be a nonempty string")
        selection = SkillSelection(**entry)
        try:
            url = urlsplit(selection.url)
            valid_url = (url.scheme == "https" and url.hostname and url.username is None
                         and url.path not in ("", "/") and not url.query and not url.fragment
                         and not any(char.isspace() or ord(char) < 32 for char in selection.url))
            url.port
        except ValueError:
            valid_url = False
        if not valid_url:
            raise SyncError("The skill URL must be a public HTTPS Git URL without credentials")
        if not _safe_path(selection.path):
            raise SyncError("The skill path must be a relative Git directory path")
        if selection.sha is not None and not re.fullmatch(r"[0-9a-fA-F]{40}", selection.sha):
            raise SyncError("The skill sha must be a full 40-character Git commit SHA")
        selections.append(SkillSelection(selection.url, selection.path,
                                         selection.sha.lower() if selection.sha else None,
                                         selection.allow_implicit_invocation, selection.description))
    return selections


def _safe_path(path: str) -> bool:
    return (
        "\\" not in path
        and "\0" not in path
        and all(part not in ("", ".", "..") and part.lower() != ".git" for part in path.split("/"))
    )


def _git_env(url: str) -> dict[str, str]:
    # Public sources require neither user Git config nor inherited repository state.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_ALLOW_PROTOCOL=urlsplit(url).scheme,
        GIT_TERMINAL_PROMPT="0",
    )
    return env


def _git(repo: Path, env: dict[str, str], *args: str) -> bytes:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=True,
        )
    except FileNotFoundError as error:
        raise SyncError("Git executable was not found on PATH") from error
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode(errors="replace").strip()
        raise SyncError(detail or f"git {args[0]} failed with exit code {error.returncode}") from error
    return result.stdout


def _write_tree(repo: Path, env: dict[str, str], tree: str, staging: Path) -> None:
    entries = _git(repo, env, "ls-tree", "-r", "-t", "-z", tree).split(b"\0")
    for entry in filter(None, entries):
        object_info, raw_path = entry.split(b"\t", 1)
        mode, kind, oid = object_info.split()
        relative = os.fsdecode(raw_path)
        if not _safe_path(relative):
            raise SyncError(f"Invalid path in the selected Git tree: {relative!r}")
        destination = staging / relative
        if kind == b"tree":
            destination.mkdir()
            continue
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise SyncError(f"Unsupported Git entry {relative!r} (mode {mode.decode()})")
        with destination.open("xb") as output:
            output.write(_git(repo, env, "cat-file", "blob", oid.decode("ascii")))
        destination.chmod(0o755 if mode == b"100755" else 0o644)


def _prepare_codex_skill(staging: Path, selection: SkillSelection) -> str:
    instructions = staging / "SKILL.md"
    if not instructions.is_file():
        raise SyncError("The selected directory has no SKILL.md file")

    lines = instructions.read_text(encoding="utf-8").split("\n")
    yaml = YAML(typ="rt")
    try:
        if not lines or lines[0] != "---":
            raise SyncError("SKILL.md must start with YAML front matter")
        try:
            end = lines.index("---", 1)
        except ValueError as error:
            raise SyncError("SKILL.md front matter is missing its closing delimiter") from error
        front_matter = yaml.load("\n".join(lines[1:end]))
    except YAMLError as error:
        raise SyncError("Invalid YAML front matter in SKILL.md") from error
    if not isinstance(front_matter, MutableMapping):
        raise SyncError("SKILL.md front matter must be a mapping")
    name = front_matter.get("name")
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise SyncError("SKILL.md name must use lowercase letters, digits and single hyphens")
    description = front_matter.get("description")
    if not isinstance(description, str) or not description.strip():
        raise SyncError("SKILL.md must have a nonempty description")
    if selection.description is not None and selection.description != description:
        front_matter["description"] = selection.description
        output = StringIO()
        yaml.dump(front_matter, output)
        instructions.write_text("---\n" + output.getvalue() + "\n".join(lines[end:]), encoding="utf-8")

    metadata_path = staging / "agents" / "openai.yaml"
    try:
        metadata = yaml.load(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, MutableMapping):
            raise SyncError("agents/openai.yaml must contain a YAML mapping")
        policy = metadata.get("policy")
        if policy is None:
            policy = {}
        if not isinstance(policy, MutableMapping):
            raise SyncError("policy in agents/openai.yaml must be a YAML mapping")
        source_value = policy.get("allow_implicit_invocation")
        value = selection.allow_implicit_invocation
        if value is None:
            value = source_value if isinstance(source_value, bool) else False
        if source_value is value:
            return name
        policy = copy(policy)
        policy["allow_implicit_invocation"] = value
        metadata["policy"] = policy
        metadata_path.parent.mkdir(exist_ok=True)
        with metadata_path.open("w", encoding="utf-8") as output:
            yaml.dump(metadata, output)
    except YAMLError as error:
        raise SyncError("Invalid YAML in agents/openai.yaml") from error
    return name


def _snapshot(root: Path) -> dict:
    """Capture file contents and types without following symbolic links."""
    result = {}
    def visit(path: Path, relative: str) -> None:
        if path.is_symlink():
            result[relative] = {"type": "symlink", "target": os.readlink(path)}
        elif path.is_dir():
            if relative:
                result[relative] = {"type": "directory"}
            for child in sorted(path.iterdir()):
                visit(child, f"{relative}/{child.name}" if relative else child.name)
        elif path.is_file():
            result[relative] = {"type": "file", "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                "executable": bool(path.stat().st_mode & 0o111)}
        else:
            result[relative] = {"type": "other"}
    if os.path.lexists(root):
        visit(root, "")
    return result


def _differences(expected: dict, current: dict) -> list[tuple[str, str]]:
    changes = []
    for path in sorted(expected.keys() | current.keys()):
        if path not in expected:
            kind = "added"
        elif path not in current:
            kind = "deleted"
        elif expected[path].get("type") != current[path].get("type"):
            kind = "type changed"
        elif expected[path].get("executable") != current[path].get("executable"):
            kind = "executable changed"
        elif expected[path] != current[path]:
            kind = "modified"
        else:
            continue
        changes.append((path or ".", kind))
    return changes


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif os.path.lexists(path):
        path.unlink()


def sync_skills(selections: list[SkillSelection], home: Path, *, dry_run: bool = False, report=None) -> list[tuple[Path, str]]:
    agents = home / ".agents"
    if not dry_run:
        agents.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".ai-harness-", dir=None if dry_run else agents) as temp:
        temporary = Path(temp)
        repositories = {}
        revisions = {}
        prepared = []
        for index, selection in enumerate(selections):
            try:
                if selection.url not in repositories:
                    repo = temporary / f"repo-{len(repositories)}"
                    repo.mkdir()
                    env = _git_env(selection.url)
                    _git(repo, env, "init", "--bare", "--object-format=sha1", "--template=")
                    repositories[selection.url] = (repo, env)
                repo, env = repositories[selection.url]
                revision = selection.sha or "HEAD"
                source_revision = (selection.url, revision)
                if source_revision not in revisions:
                    _git(repo, env, "fetch", "--no-tags", "--no-recurse-submodules", "--depth=1", "--", selection.url, revision)
                    sha = _git(repo, env, "rev-parse", "--verify", "FETCH_HEAD").decode("ascii").strip()
                    if (selection.sha and sha != selection.sha) or _git(repo, env, "cat-file", "-t", sha) != b"commit\n":
                        raise SyncError("Git did not return the requested commit")
                    revisions[source_revision] = sha
                sha = revisions[source_revision]
                tree = f"{sha}:{selection.path}"
                if _git(repo, env, "cat-file", "-t", tree) != b"tree\n":
                    raise SyncError("The selected path is not a Git directory")
                staging = temporary / f"skill-{index}"
                staging.mkdir()
                _write_tree(repo, env, tree, staging)
                name = _prepare_codex_skill(staging, selection)
                prepared.append((selection, sha, staging, name))
            except (SyncError, OSError, UnicodeError) as error:
                raise SyncError(f"{selection.url} at {selection.sha or 'HEAD'} ({selection.path}): {error}") from error

        lock = os.open(agents, os.O_RDONLY | os.O_DIRECTORY) if agents.exists() else None
        try:
            if lock is not None:
                fcntl.flock(lock, fcntl.LOCK_EX)
            skills = agents / "skills"
            if not dry_run:
                skills.mkdir(exist_ok=True)
            state_path = agents / ".ai-harness-skills.json"
            try:
                state = json.loads(state_path.read_text()) if state_path.exists() else {}
                if not isinstance(state, dict):
                    raise ValueError("expected an object")
            except (ValueError, OSError) as error:
                raise SyncError(f"Cannot read installation state: {error}") from error
            names = [item[3] for item in prepared]
            if len(names) != len(set(names)):
                raise SyncError("Multiple skills have the same installation name")
            for name, owner in state.items():
                if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or not isinstance(owner, dict):
                    raise SyncError("Invalid installation state")
            changes = []
            new_state = {}
            for selection, sha, staging, name in prepared:
                destination = skills / name
                owner = state.get(name)
                exists = os.path.lexists(destination)
                desired = _snapshot(staging)
                current = _snapshot(destination)
                same = exists and current == desired
                action = "unchanged" if same else ("update" if owner else "replace" if exists else "install")
                if report is not None:
                    report.append((action, destination, sha))
                    if exists and not same:
                        baseline = owner.get("snapshot") if owner else desired
                        if not isinstance(baseline, dict):
                            report.append(("baseline unavailable", destination, None))
                        else:
                            for path, kind in _differences(baseline, current):
                                report.append((f"local {kind}", destination / path, None))
                if not same:
                    changes.append((destination, staging))
                new_state[name] = {"url": selection.url, "path": selection.path, "sha": sha, "snapshot": desired}
            for name in sorted(state.keys() - set(names)):
                destination = skills / name
                if not os.path.lexists(destination):
                    continue
                if report is not None:
                    report.append(("remove", destination, None))
                    baseline = state[name].get("snapshot")
                    if not isinstance(baseline, dict):
                        report.append(("baseline unavailable", destination, None))
                    else:
                        for path, kind in _differences(baseline, _snapshot(destination)):
                            report.append((f"local {kind}", destination / path, None))
                changes.append((destination, None))
            if not dry_run:
                state_temp = temporary / "state.json"
                state_temp.write_text(json.dumps(new_state, indent=2) + "\n")
                applied = []
                try:
                    for index, (destination, staging) in enumerate(changes):
                        backup = temporary / f"backup-{index}"
                        if os.path.lexists(destination):
                            destination.rename(backup)
                        applied.append((destination, backup))
                        if staging is not None:
                            staging.rename(destination)
                    os.replace(state_temp, state_path)
                except OSError:
                    for destination, backup in reversed(applied):
                        _remove(destination)
                        if os.path.lexists(backup):
                            backup.rename(destination)
                    raise
            return [(skills / name, sha) for _, sha, _, name in prepared]
        finally:
            if lock is not None:
                os.close(lock)


def sync_skill(selection: SkillSelection, home: Path) -> tuple[Path, str]:
    return sync_skills([selection], home)[0]
