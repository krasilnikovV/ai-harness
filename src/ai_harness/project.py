import os
import stat
import subprocess
import tempfile
from pathlib import Path


class PrepareError(RuntimeError):
    pass


PRIVATE = ".private"
INSTRUCTIONS = "AGENTS.md"
LINK_TARGET = ".private/AGENTS.md"
EXCLUSIONS = (b"/.private/", b"/AGENTS.md")
DIRECTORIES = (
    "docs", "docs/adr", "docs/specs", "tickets", "plans",
    "config", "config/matt-pocock",
)
STARTER_FILES = {
    INSTRUCTIONS: """# Project instructions

Paths are relative to the project root.

- Read `.private/docs/architecture.md` for the project architecture and
  `.private/docs/adr/` for architecture decisions.
- Read `.private/GLOSSARY.md` for project terminology.
- Keep specifications in `.private/docs/specs/`, tickets in
  `.private/tickets/`, and work plans in `.private/plans/`.
- Keep private context in the separate Git repository at `.private/`.
""",
    "GLOSSARY.md": "# Glossary\n",
    "docs/architecture.md": "# Architecture\n",
}


def _git(
    directory: Path, *args: str, allow_no_match: bool = False
) -> subprocess.CompletedProcess[bytes]:
    # Derive repository paths from the working directory, including for the nested Git.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    try:
        result = subprocess.run(
            ["git", "-C", str(directory), *args],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
        )
    except OSError as error:
        raise PrepareError(f"{directory}: could not run Git: {error}") from error
    if result.returncode != 0 and not (allow_no_match and result.returncode == 1):
        reason = result.stderr.decode(errors="replace").strip()
        raise PrepareError(f"{directory}: git {args[0]} failed: {reason or result.returncode}")
    return result


def _git_path(directory: Path, *args: str) -> Path:
    return Path(os.fsdecode(_git(directory, "rev-parse", *args).stdout.removesuffix(b"\n")))


def _expect_type(path: Path, expected: str) -> bool:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return False
    matches = stat.S_ISDIR(mode) if expected == "directory" else stat.S_ISREG(mode)
    if not matches:
        raise PrepareError(f"{path}: expected a regular {expected}")
    return True


def _add_exclusions(exclude: Path) -> None:
    original = exclude.read_bytes() if _expect_type(exclude, "file") else b""
    missing = [rule for rule in EXCLUSIONS if rule not in original.splitlines()]
    if missing:
        exclude.parent.mkdir(parents=True, exist_ok=True)
        try:
            with exclude.open("ab") as stream:
                separator = b"\n" if original and not original.endswith(b"\n") else b""
                stream.write(separator + b"\n".join(missing) + b"\n")
        except OSError as error:
            raise PrepareError(f"{exclude}: could not append exclusions: {error}") from error


def _write_starter(path: Path, content: str) -> None:
    if _expect_type(path, "file"):
        return
    try:
        # Publish a complete file without replacing content from another run.
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            try:
                os.link(stream.name, path)
            except FileExistsError:
                _expect_type(path, "file")
    except OSError as error:
        raise PrepareError(f"{path}: could not create starter file: {error}") from error


def prepare_project(directory: Path) -> Path:
    root = _git_path(directory, "--show-toplevel")
    git_dir = _git_path(root, "--absolute-git-dir")
    common_dir = _git_path(root, "--path-format=absolute", "--git-common-dir")
    if git_dir.resolve() != common_dir.resolve():
        raise PrepareError(f"{root}: run project prepare in the main Git worktree")

    tracked = _git(
        root, "ls-files", "-z", "--",
        ":(top,icase,literal)AGENTS.md", ":(top,icase,literal).private",
    ).stdout
    if tracked:
        path = root / os.fsdecode(tracked.split(b"\0", 1)[0])
        raise PrepareError(f"{path}: already tracked in the main Git index")

    link = root / INSTRUCTIONS
    if link.is_symlink():
        if os.readlink(link) != LINK_TARGET:
            raise PrepareError(f"{link}: expected a symlink to {LINK_TARGET}")
    elif link.exists():
        raise PrepareError(f"{link}: path already exists")

    private = root / PRIVATE
    _expect_type(private, "directory")
    private_git = private / ".git"
    has_git = _expect_type(private_git, "directory")
    if has_git and (
        _git_path(private, "--show-toplevel") != private
        or _git_path(private, "--absolute-git-dir").resolve() != private_git
        or _git_path(private, "--path-format=absolute", "--git-common-dir").resolve() != private_git
    ):
        raise PrepareError(f"{private_git}: expected a standalone Git repository")
    for name in DIRECTORIES:
        _expect_type(private / name, "directory")
    for name in STARTER_FILES:
        _expect_type(private / name, "file")

    exclude = _git_path(root, "--path-format=absolute", "--git-path", "info/exclude")
    _add_exclusions(exclude)
    for name in (PRIVATE + "/", INSTRUCTIONS):
        ignored = _git(root, "check-ignore", "--no-index", "-q", "--", name, allow_no_match=True)
        if ignored.returncode != 0:
            raise PrepareError(f"{root / name}: Git did not apply the local exclusion in {exclude}")

    private.mkdir(exist_ok=True)
    if not has_git:
        _git(private, "init", "--template=")
    for name in DIRECTORIES:
        (private / name).mkdir(exist_ok=True)
    for name, content in STARTER_FILES.items():
        _write_starter(private / name, content)
    try:
        link.symlink_to(LINK_TARGET)
    except FileExistsError:
        if not link.is_symlink() or os.readlink(link) != LINK_TARGET:
            raise
    return private
