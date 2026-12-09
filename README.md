# AI Harness

Restore a user-level Codex CLI skill set on macOS or Linux. The starter profile
installs 28 engineering and productivity skills from two pinned Git commits.
It takes `backlog-refinement`, `domain-modeling`, `grill-with-docs`, and
`to-tickets-draft` from
[krasilnikovV/skills](https://github.com/krasilnikovV/skills/tree/110d80fd8f62b9bfc95f91ce15912f830ce232ed)
and the other 24 skills from
[Matt Pocock's skills](https://github.com/mattpocock/skills/tree/1fffdf0c54d934d4cde43044cdf7477ec5284dfd)
at a pinned commit. It includes `triage` and `wayfinder` and excludes
`setup-matt-pocock-skills`.

## Install the starter set

With Git, Python 3.11 or newer, and uv installed, you can install Harness
directly from GitHub without cloning the repository:

```sh
uv tool install 'git+https://github.com/krasilnikovV/ai-harness.git'
```

Replace `OWNER` with the GitHub user or organization that owns the repository.
You can also run `uv tool install .` from a checkout or install a built wheel
with `uv tool install /path/to/ai_harness-0.1.0-py3-none-any.whl`.

To update Harness from GitHub, run

```sh
uv tool install --reinstall 'git+https://github.com/krasilnikovV/ai-harness.git'
```

Then run this command from any directory:

```sh
ai-harness skills sync
```

Harness fetches the skills from public Git, installs them in
`$HOME/.agents/skills`, and reports the commit for each skill. Open a fresh
Codex session to select a skill from the `$` picker. Codex can also choose
`code-review`, `domain-modeling`, `grilling`, `tdd`, and `writing-for-agents`
based on the task.

For project-specific engineering workflows, add an `## Agent skills` section
to the project's `AGENTS.md`. Link it to Markdown files describing the issue
tracker, triage labels, and where the skills should read domain documentation.
Use the [upstream templates](https://github.com/mattpocock/skills/tree/1fffdf0c54d934d4cde43044cdf7477ec5284dfd/skills/engineering/setup-matt-pocock-skills)
as a starting point.

When updating an older starter installation, run `ai-harness skills sync --dry-run`
to preview skill additions, updates, and removals.

## Use a personal profile

Save a TOML profile at `$HOME/.config/ai-harness/profile.toml` or select one
explicitly with `ai-harness skills sync --profile /path/to/profile.toml`.
Harness uses the explicit path first, then the personal profile, then the
bundled starter profile. Each profile defines the entire desired set.

```toml
[[skills]]
url = "https://github.com/mattpocock/skills.git"
path = "skills/engineering/tdd"
sha = "1fffdf0c54d934d4cde43044cdf7477ec5284dfd"
```

Use a public HTTPS Git URL and add one `[[skills]]` entry per skill.
Omit `sha` to follow the source's default branch. Set
`allow_implicit_invocation = true` on an entry to let Codex select it
automatically. When omitted, Harness preserves the source's setting and uses
manual invocation if the source has no setting.

Run `ai-harness skills sync --dry-run` to preview affected paths and local
changes. Sync replaces same-named manual installations and removes skills
that Harness installed but the current profile omits. Set `skills = []` in
your personal profile to remove all Harness-managed installations.

## Disable Codex Apps and plugins

```sh
ai-harness codex disable-plugins --dry-run
ai-harness codex disable-plugins
```

The preview shows the configuration path, both flag values, and the downloaded
packages selected for removal. Close Codex CLI and JetBrains Air sessions before
applying the changes.

Harness uses `CODEX_HOME` when set to a nonempty value and `~/.codex` otherwise.
The command first sets `apps = false` and `plugins = false` in `[features]` in
`config.toml`, then removes downloaded packages from known remote marketplaces.
If cleanup is interrupted, run the command again to remove the remaining packages.
