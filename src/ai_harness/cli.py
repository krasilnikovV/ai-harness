import os
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .codex import CodexPlanError, apply_disable_plugins, plan_disable_plugins
from .project import PrepareError, prepare_project
from .skills import SyncError, read_profile, select_profile, sync_skills

app = typer.Typer(
    help="Restore a personal coding agent environment.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)
skills = typer.Typer(help="Manage the personal skill set.", no_args_is_help=True)
app.add_typer(skills, name="skills")
project = typer.Typer(help="Manage private project context.", no_args_is_help=True)
app.add_typer(project, name="project")
codex = typer.Typer(help="Manage the Codex environment.", no_args_is_help=True)
app.add_typer(codex, name="codex")


@codex.command()
def disable_plugins(
    dry_run: Annotated[bool, typer.Option(help="Preview changes without applying them.")] = False,
) -> None:
    """Disable Codex Apps and plugins and clear downloaded plugin packages.

    Close Codex CLI and JetBrains Air sessions before applying changes.
    """
    try:
        plan = plan_disable_plugins(Path.home(), os.environ.get("CODEX_HOME"))
        if not dry_run:
            removed = apply_disable_plugins(plan)
    except (CodexPlanError, OSError, RuntimeError) as error:
        Console(stderr=True).print(Text(f"ai-harness: {error}"), soft_wrap=True)
        raise typer.Exit(code=1) from error

    console = Console()
    console.print(Text(f"Config: {plan.config_path}"), soft_wrap=True)
    if not dry_run:
        console.print(Text(f"Removed downloaded plugin packages: {removed}"), soft_wrap=True)
        return
    console.print(Text("[features]"), soft_wrap=True)
    for name, value in plan.features:
        console.print(Text(f"{name} = {str(value).lower()}"), soft_wrap=True)
    if plan.package_paths:
        console.print(Text("Packages to remove:"), soft_wrap=True)
        for path in plan.package_paths:
            console.print(Text(str(path)), soft_wrap=True)
    else:
        console.print(Text("No downloaded plugin packages to remove."), soft_wrap=True)
    console.print(Text("Close Codex CLI and JetBrains Air sessions before applying changes."), soft_wrap=True)


@project.command()
def prepare() -> None:
    """Prepare private context in the current Git project."""
    try:
        destination, missing_links = prepare_project(Path.cwd())
    except (PrepareError, OSError) as error:
        Console(stderr=True).print(Text(f"ai-harness: {error}"), soft_wrap=True)
        raise typer.Exit(code=1) from error
    if missing_links:
        paths = ", ".join(missing_links)
        Console(stderr=True).print(
            Text(f"ai-harness: warning: {destination / 'AGENTS.md'}: "
                 f"missing links to project settings: {paths}"),
            soft_wrap=True,
        )
    Console().print(Text(f"Prepared private context at {destination}"), soft_wrap=True)


@skills.command()
def sync(
    profile: Annotated[Path | None, typer.Option(help="Override ~/.config/ai-harness/profile.toml or the bundled starter profile.")] = None,
    dry_run: Annotated[bool, typer.Option(help="Preview changes without applying them.")] = False,
) -> None:
    """Install the Codex skills selected in a profile."""
    try:
        home = Path.home()
        selection = read_profile(select_profile(profile, home))
        report = []
        results = sync_skills(selection, home, dry_run=dry_run, report=report)
    except (SyncError, OSError, RuntimeError) as error:
        console = Console(stderr=True)
        if console.is_terminal:
            console.print(Panel(Text(str(error)), title="Installation failed", border_style="red"))
        else:
            console.print(Text(f"ai-harness: {error}"), soft_wrap=True)
        raise typer.Exit(code=1) from error

    console = Console()
    for action, destination, sha in report:
        suffix = f" (commit {sha})" if sha else ""
        console.print(Text(f"{action}: {destination}{suffix}"), soft_wrap=True)
    if report or dry_run:
        return
    for destination, sha in results:
        if console.is_terminal:
            details = Table.grid(padding=(0, 2))
            details.add_column(style="bold")
            details.add_column(overflow="fold")
            details.add_row("Skill", Text(destination.name))
            details.add_row("Path", Text(str(destination)))
            details.add_row("Commit", Text(sha))
            console.print(Panel(details, title="Codex skill installed", border_style="green"))
        else:
            console.print(Text(f"Installed {destination.name} at {destination} (commit {sha})"), soft_wrap=True)
