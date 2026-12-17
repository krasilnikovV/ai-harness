# AI Harness

AI Harness is a command-line tool for restoring your Codex skills on a new
machine and setting up private project instructions in a separate Git
repository. Use the same skill profile across projects and keep each project's
instructions, specs, and plans alongside its code with their own Git history.

## Quick start

Requires Git, Python 3.11 or newer, and uv on macOS or Linux. Make sure uv's
tool bin directory (shown by `uv tool dir --bin`) is on your `PATH`.

```sh
uv tool install 'git+https://github.com/krasilnikovV/ai-harness.git'
ai-harness skills sync --dry-run
```

On a fresh setup, the preview lists the bundled skills as `install` actions,
with a destination under `~/.agents/skills/` and a commit for each skill.
On an existing setup, check the preview for replacements, removals, and local
edits before applying it.

```sh
ai-harness skills sync
```

Open a new Codex session and use the `$` picker to invoke an installed skill.
The starter profile pins the [krasilnikovV/skills][skills-bundle] bundle to one
commit and also includes Matt Pocock's `to-spec`, `research`, and `handoff`,
plus adewale's `good-readme`. Codex can select `research` and `good-readme`
automatically. See the [bundled starter profile](src/ai_harness/starter.toml)
for the full list and exact revisions.

[skills-bundle]: https://github.com/krasilnikovV/skills

## Prepare private project instructions

Run this in the main working tree of an existing Git repository. For a new
project, run `git init` first. Preparing a project works independently of
skill sync.

```sh
ai-harness project prepare
```

Harness initializes a separate Git repository in `.private/`, writes starter
instructions and settings for the backlog, issue tracker, triage labels, and
domain docs, and links the root `AGENTS.md` to `.private/AGENTS.md`. It adds
both paths to the main repository's local Git exclusions in `info/exclude` so
ordinary `git add` skips them.

Edit the starter instructions in `.private/AGENTS.md`. To reuse an existing
private context in a fresh clone of the project, clone its repository into
`.private/` before running `ai-harness project prepare` there. Rerunning the command
preserves existing private instructions and settings. If another file or
link already occupies the root `AGENTS.md` path, the command reports the
conflict.

## Use your own skill profile

Save this example as `codex-profile.toml` in your current directory.

```toml
[[skills]]
url = "https://github.com/adewale/good-readme.git"
path = "skills/good-readme"
sha = "17c42e29537ab9316339b73d57cbc74316cf01bd"
allow_implicit_invocation = true
description = "Use when creating, editing, or reviewing README files."
```

```sh
ai-harness skills sync --profile ./codex-profile.toml --dry-run
```

The preview shows the changes needed to make `good-readme` the only
Harness-managed skill. Review it, then rerun the command without
`--dry-run` to apply the profile. Harness uses `--profile` first, then
`~/.config/ai-harness/profile.toml`, then the bundled starter profile.

| Field | What it controls |
| --- | --- |
| `url` | Required public HTTPS Git repository URL. |
| `path` | Required path to the skill directory within the repository. |
| `sha` | Full 40-character commit SHA. Omit it to follow the default branch. |
| `allow_implicit_invocation` | Set to `true` to let Codex select the skill automatically or `false` for manual invocation. If omitted, Harness uses the source's setting when present and defaults to manual invocation. |
| `description` | Optional description override that Codex uses to match tasks. |

A profile describes the full desired set. Add one `[[skills]]` entry per
skill. Sync can replace a same-named manual installation and removes
Harness-managed skills omitted from the profile. Use `skills = []` to remove
all Harness-managed skills. When changing the revision of the
krasilnikovV/skills bundle, keep its entries on the same commit so their
dependencies stay in sync.

## Disable Codex Apps and plugins

```sh
ai-harness codex disable-plugins --dry-run
```

The preview shows the configuration file, the flag values, and the downloaded
packages selected for removal. Close Codex CLI and JetBrains Air sessions
before applying the changes.

```sh
ai-harness codex disable-plugins
```

Harness sets `apps = false` and `plugins = false` in `[features]` in the
user's `config.toml` under `CODEX_HOME` (defaults to `~/.codex`). It then
removes downloaded packages from known remote marketplaces. If cleanup is
interrupted, rerun the command to remove the remaining packages.

## Update AI Harness

Reinstall from GitHub to pick up the latest changes.

```sh
uv tool install --reinstall 'git+https://github.com/krasilnikovV/ai-harness.git'
```

Run `ai-harness skills sync --dry-run` to review any changes to the skill set
before applying them.

## Development

From a checkout, use `uv tool install .` to install the local version and
`uv run pytest` to run the test suite.

## License

[MIT License](LICENSE)
