# AI Harness

AI Harness is a project for managing the local environment of coding agents.
The first building block is a library of reusable [Agent Skills](https://agentskills.io/specification)
for Codex, Claude Code, and OpenCode. You choose which skills each agent can use.

The skill library is available now. Installation is manual. The Harness CLI,
synchronization, environment diagnostics, and management of instructions, MCP,
hooks, and permissions are planned.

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

## Repository layout and sources

- `skills/` holds the skill catalog. Keep each skill's supporting files beside
  its `SKILL.md`.
- `bin/link-claude` is a legacy helper for a setup where skills already live in
  `~/.agents/skills`. It links every skill in that folder and can replace
  existing symlinks. Use the manual steps above for a selected skill from this
  repository.
- [SOURCES.md](SOURCES.md) records skill provenance.
- [third-party/](third-party/) holds third-party license notices. The
  repository-wide license is pending.
