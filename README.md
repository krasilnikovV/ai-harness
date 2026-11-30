# AI Harness

A collection of reusable [Agent Skills](https://agentskills.io/specification)
for Codex, Claude Code, and OpenCode on macOS and Linux. Pick a skill from the
catalog and follow the [installation steps](#install-one-skill) for your agent.

## Skill catalog

| Skill | Use it to |
| --- | --- |
| [diagnosing-bugs](skills/diagnosing-bugs/SKILL.md) | Investigate hard-to-reproduce or complex bugs. |
| [grill-me](skills/grill-me/SKILL.md) | Stress-test a design or plan through questions. |
| [handoff](skills/handoff/SKILL.md) | Record the state of a task for a fresh agent session. |
| [research](skills/research/SKILL.md) | Verify technical claims against primary sources. |
| [review-change](skills/review-change/SKILL.md) | Review changes for correctness, requirements, and test quality. |
| [writing-for-agents](skills/writing-for-agents/SKILL.md) | Write concise instructions and skills for coding agents. |

## Install one skill

### Install a pinned Codex skill with Harness

With Git, Python 3.11 or newer, and uv installed, run `uv tool install .` from
this checkout. Save a personal TOML profile outside the checkout with one or more entries.

```toml
[[skills]]
url = "https://example.org/owner/skills.git"
path = "skills/example"
sha = "0123456789abcdef0123456789abcdef01234567"
```

Replace these values with a public Git URL, the skill directory, and its full
commit SHA. Omit `sha` to follow the source’s default branch. Add further
`[[skills]]` entries to install multiple skills. Run `ai-harness skills sync --profile /path/to/profile.toml` from any
directory. Harness installs into `$HOME/.agents/skills`, reports the verified
commit for each skill, and updates installations managed by Harness. In a fresh Codex session,
select the skill with the `$` picker.

Run `ai-harness skills sync --profile /path/to/profile.toml --dry-run` to
preview affected paths and local changes. Sync replaces a same-named manual
installation and removes Harness installations omitted from the profile. Set
`skills = []` in the profile to remove all Harness-managed installations.
The preview reports when an older installation has no recorded baseline.

To control automatic selection, add `allow_implicit_invocation = true` or
`allow_implicit_invocation = false` to an individual `[[skills]]` entry and
sync again. When the field is omitted, Harness preserves the source skill's
setting, or uses manual invocation if the source has no setting. Open a fresh
Codex session after syncing. Explicit invocation remains available in either mode.

### Install manually

Use an existing checkout on macOS or Linux. Open a terminal in its root and
read the chosen `SKILL.md` before installing it. Copy the entire skill
directory so that relative references and agent metadata remain available.

| Agent | Default folder for a global skill | Native documentation |
| --- | --- | --- |
| Codex | `$HOME/.agents/skills` | [Codex skills](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) |
| Claude Code | `$HOME/.claude/skills` | [Claude Code skill locations](https://code.claude.com/docs/en/skills#choose-where-skills-load) |
| OpenCode | `${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills` | [OpenCode V2](https://opencode.ai/docs/skills/), [OpenCode V1](https://opencode.ai/v1/docs/skills/) |

OpenCode also discovers skills from the default Codex and Claude Code folders.
If a skill is already visible there, skip another copy for OpenCode. If you use
both Codex and Claude Code, OpenCode may discover both copies. Check for
matching names in your project, plugins, and other configured sources as well.

The example installs `diagnosing-bugs` for Codex. Change `skill` and
`skill_root` to select another skill or agent. Use your agent's configured
location if it differs from the defaults.

```sh
(
  set -eu
  skill=diagnosing-bugs
  skill_root="$HOME/.agents/skills"
  source_dir="./skills/$skill"
  target_dir="$skill_root/$skill"

  if [ ! -f "$source_dir/SKILL.md" ]; then
    printf 'Skill not found: %s\n' "$source_dir" >&2
    exit 1
  fi

  mkdir -p "$skill_root"
  if ! mkdir "$target_dir"; then
    printf 'Could not create a new skill directory: %s\n' "$target_dir" >&2
    exit 1
  fi
  cp -RP "$source_dir/." "$target_dir/"
)
```

The commands refuse to overwrite an existing entry, including a broken symlink.
If copying fails after the directory is created, move that partial directory
outside the agent's discovery paths before retrying.

## Use a skill on demand

Each skill is configured for explicit invocation in Codex, Claude Code, and
OpenCode V2. Open a fresh session after installing and invoke the skill when
you need it. For example, after installing `review-change`:

| Agent | Example |
| --- | --- |
| Codex | `$review-change Review the current diff` |
| Claude Code | `/review-change Review the current diff` |
| OpenCode V2 | `@review-change Review the current diff` |

OpenCode V1 can discover installed skills automatically. For one-off use
without installing a skill, ask the agent to read and follow the skill's
`SKILL.md` from the checkout. The agent needs read access to that directory
and its supporting files. [OpenCode V1 skill discovery](https://opencode.ai/v1/docs/skills/#understand-discovery)

In Air, check that the selected agent can see the native installation in a
new session. You can also attach an available skill to a request manually.
If Air and the terminal show different skills, check the agent's discovery
paths and **Settings → AI → Skills** for IDE-managed and bundled skills.
[Air skills documentation](https://www.jetbrains.com/help/air/air-in-ides-extend-agent-capabilities.html)

## Update or remove

- To update a manually installed copy, move the old directory to a backup
  outside all skill discovery paths, then repeat the installation from the new
  checkout. To remove the copy from discovery, move it out of those paths.
  Other installations of the same skill can still be discovered.

## Sources and licenses

See [SOURCES.md](SOURCES.md) for where the skills come from and
[third-party/](third-party/) for third-party license notices.
