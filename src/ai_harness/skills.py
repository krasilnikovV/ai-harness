import fcntl
import os
import re
import subprocess
import tempfile
import tomllib
from collections.abc import MutableMapping
from copy import copy
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from ruamel.yaml import YAML, YAMLError


class SyncError(Exception):
    pass


@dataclass(frozen=True)
class SkillSelection:
    url: str
    path: str
    sha: str


def read_profile(path: Path) -> SkillSelection:
    try:
        with path.open("rb") as profile:
            data = tomllib.load(profile)
    except ValueError as error:
        raise SyncError(f"Invalid TOML profile: {path}") from error

    skills = data.get("skills")
    if not isinstance(skills, list) or len(skills) != 1:
        raise SyncError("The profile must contain exactly one [[skills]] entry")
    entry = skills[0]
    if (
        not isinstance(entry, dict)
        or entry.keys() != {"url", "path", "sha"}
        or not all(isinstance(value, str) for value in entry.values())
    ):
        raise SyncError("The skill entry must contain string fields url, path and sha")
    selection = SkillSelection(**entry)
    try:
        url = urlsplit(selection.url)
        valid_url = (
            url.scheme == "https"
            and url.hostname
            and url.username is None
            and url.path not in ("", "/")
            and not url.query
            and not url.fragment
            and not any(char.isspace() or ord(char) < 32 for char in selection.url)
        )
        # Parsing the port also checks for malformed or out-of-range values.
        url.port
    except ValueError:
        valid_url = False
    if not valid_url:
        raise SyncError("The skill URL must be a public HTTPS Git URL without credentials")
    if not _safe_path(selection.path):
        raise SyncError("The skill path must be a relative Git directory path")
    if not re.fullmatch(r"[0-9a-fA-F]{40}", selection.sha):
        raise SyncError("The skill sha must be a full 40-character Git commit SHA")
    return SkillSelection(selection.url, selection.path, selection.sha.lower())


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


def _prepare_codex_skill(staging: Path) -> str:
    instructions = staging / "SKILL.md"
    if not instructions.is_file():
        raise SyncError("The selected directory has no SKILL.md file")

    lines = instructions.read_text(encoding="utf-8").splitlines()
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
        if policy.get("allow_implicit_invocation") is False:
            return name
        policy = copy(policy)
        policy["allow_implicit_invocation"] = False
        metadata["policy"] = policy
        metadata_path.parent.mkdir(exist_ok=True)
        with metadata_path.open("w", encoding="utf-8") as output:
            yaml.dump(metadata, output)
    except YAMLError as error:
        raise SyncError("Invalid YAML in agents/openai.yaml") from error
    return name


def sync_skill(selection: SkillSelection, home: Path) -> tuple[Path, str]:
    agents = home / ".agents"
    try:
        with tempfile.TemporaryDirectory(prefix="ai-harness-git-") as temp:
            repo = Path(temp)
            env = _git_env(selection.url)
            _git(repo, env, "init", "--bare", "--object-format=sha1", "--template=")
            _git(
                repo, env, "fetch", "--no-tags", "--no-recurse-submodules", "--depth=1",
                "--", selection.url, selection.sha,
            )
            sha = _git(repo, env, "rev-parse", "--verify", "FETCH_HEAD").decode("ascii").strip()
            if sha != selection.sha or _git(repo, env, "cat-file", "-t", sha) != b"commit\n":
                raise SyncError("Git did not return the requested commit")
            tree = f"{sha}:{selection.path}"
            if _git(repo, env, "cat-file", "-t", tree) != b"tree\n":
                raise SyncError("The selected path is not a Git directory")

            agents.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".ai-harness-", dir=agents) as temp_stage:
                staging = Path(temp_stage) / "skill"
                staging.mkdir()
                _write_tree(repo, env, tree, staging)
                name = _prepare_codex_skill(staging)
                # Serialize competing Harness installs before checking and publishing the target.
                lock = os.open(agents, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    skills = agents / "skills"
                    skills.mkdir(exist_ok=True)
                    destination = skills / name
                    if os.path.lexists(destination):
                        raise SyncError(f"Installation path is already occupied: {destination}")
                    staging.rename(destination)
                finally:
                    os.close(lock)
    except (SyncError, OSError, UnicodeError) as error:
        raise SyncError(f"{selection.url} at {selection.sha} ({selection.path}): {error}") from error
    return destination, sha
