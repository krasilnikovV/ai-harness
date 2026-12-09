import fcntl
import os
import re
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
POCOCK_CONFIG = "config/matt-pocock"
BACKLOG_CONFIG = "config/backlog.md"
BACKLOG_PATH = f"{PRIVATE}/{BACKLOG_CONFIG}"
DIRECTORIES = (
    "docs", "docs/adr", "docs/specs", "tickets", "plans",
    "config", POCOCK_CONFIG,
)
SKILL_DOCS = {
    "Issue tracker": "issue-tracker.md",
    "Triage labels": "triage-labels.md",
    "Domain docs": "domain.md",
}
SKILL_PATHS = tuple(f".private/{POCOCK_CONFIG}/{name}" for name in SKILL_DOCS.values())
AGENT_SKILLS_BLOCK = "## Agent skills\n" + "".join(
    f"\n### {heading}\n\nSee `{path}`.\n"
    for heading, path in zip(SKILL_DOCS, SKILL_PATHS)
)
STARTER_FILES = {
    INSTRUCTIONS: f"""# Project instructions

Paths are relative to the project root.

- Read `.private/docs/architecture.md` for the project architecture and
  `.private/docs/adr/` for architecture decisions.
- Read `.private/GLOSSARY.md` for project terminology.
- Keep specifications in `.private/docs/specs/`, tickets in
  `.private/tickets/`, and work plans in `.private/plans/`.
- Keep private context in the separate Git repository at `.private/`.
- When reading or updating the backlog, follow `{BACKLOG_PATH}`.

""" + AGENT_SKILLS_BLOCK,
    "GLOSSARY.md": "# Glossary\n",
    "docs/architecture.md": "# Architecture\n",
    BACKLOG_CONFIG: """# Backlog

Read and update the backlog in `.private/docs/backlog.md` relative to the project
root. Create the file when adding the first backlog item if it does not exist.

<!-- Project setup: Replace the instructions above to use a different Markdown
path or a tracker. Name the tracker and project, and specify which items
belong to the backlog. For example, read issues with the label `epic` and
apply that label when adding an item. You can also specify a saved view and
the fields to set so new items appear in it. -->
""",
    f"{POCOCK_CONFIG}/issue-tracker.md": """# Issue tracker: Local Markdown

Resolve all paths from the project root. Use the paths in this project configuration
when a skill gives a different example path, including `.scratch/`.

## Conventions

- Publish each specification to `.private/docs/specs/<feature-slug>.md`.
- Publish one implementation ticket per file at
  `.private/tickets/<feature-slug>/<NN>-<slug>.md`. Create parent directories as needed.
- Number tickets from `01` in dependency order. Use `Blocked by` near the top
  to list blocker numbers or titles, or `None` if there are no blockers.
- Record the triage state in `Status` near the top. New implementation tickets
  use the value mapped to `ready-for-agent` in
  `.private/config/matt-pocock/triage-labels.md` unless directed otherwise.
- Fetch tickets by path or by number within the feature. Append comments under
  `## Comments` in the relevant file.

## Wayfinding operations

- Store the map at `.private/tickets/<effort>/map.md`. Store each decision in
  a child ticket at `.private/tickets/<effort>/<NN>-<slug>.md`, numbered from `01`.
- Record the question in the ticket body and its `Type` near the top
  (`research`, `prototype`, `grilling`, or `task`).
- Record dependencies by ticket number in `Blocked by`. All blockers must
  have `Status: resolved` before a ticket can be taken.
- Find the frontier by scanning the effort directory for decision tickets with a
  `Type` field that are open, unblocked, and unclaimed. Take the lowest number.
- Claim the ticket by saving `Status: claimed` before working on it.
- Resolve the ticket by adding an `## Answer` section and setting
  `Status: resolved`. Add a short summary and link to the ticket in
  the map's Decisions so far section.
""",
    f"{POCOCK_CONFIG}/domain.md": """# Domain docs

Resolve all paths from the project root. This project uses one domain context
by default. Read `.private/GLOSSARY.md` for terminology and relevant decisions
in `.private/docs/adr/`. Record new terms and decisions in those locations.

If the project uses multiple contexts and `.private/GLOSSARY-MAP.md` exists,
read it first and follow its links to the relevant glossaries and ADRs.
""",
    f"{POCOCK_CONFIG}/triage-labels.md": """# Triage labels

| State role | Local Status value |
| --- | --- |
| needs-triage | needs-triage |
| needs-info | needs-info |
| ready-for-agent | ready-for-agent |
| ready-for-human | ready-for-human |
| wontfix | wontfix |
""",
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


def _missing_links(content: bytes, paths: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(
        path for path in paths
        if not re.search(
            rb"(?<![\w./-])" + re.escape(path.encode()) + rb"(?![\w./-])",
            content,
        )
    )


def _ensure_instruction_links(instructions: Path) -> tuple[str, ...]:
    # Lock across reading and appending so two prepares cannot add duplicate blocks.
    with instructions.open("rb") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        original = stream.read()
        missing_backlog = _missing_links(original, (BACKLOG_PATH,))
        block = re.search(
            rb"(?m)^ {0,3}##[ \t]+Agent skills(?:[ \t]+#+)?[ \t]*\r?$[\s\S]*?"
            rb"(?=^ {0,3}#{1,2}[ \t]|\Z)",
            original,
        )
        if block:
            return _missing_links(block.group(), SKILL_PATHS) + missing_backlog
        newline = b"\r\n" if b"\r\n" in original else b"\n"
        separator = b""
        if original and not original.endswith(newline * 2):
            separator = newline if original.endswith(b"\n") else newline * 2
        with instructions.open("ab") as append_stream:
            append_stream.write(separator + AGENT_SKILLS_BLOCK.encode().replace(b"\n", newline))
    return missing_backlog


def prepare_project(directory: Path) -> tuple[Path, tuple[str, ...]]:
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
    missing_links = _ensure_instruction_links(private / INSTRUCTIONS)
    try:
        link.symlink_to(LINK_TARGET)
    except FileExistsError:
        if not link.is_symlink() or os.readlink(link) != LINK_TARGET:
            raise
    return private, missing_links
