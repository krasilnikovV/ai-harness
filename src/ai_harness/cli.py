import argparse
import sys
from pathlib import Path

from .skills import SyncError, read_profile, sync_skill


def main():
    parser = argparse.ArgumentParser(prog="ai-harness")
    commands = parser.add_subparsers(dest="command", required=True)
    skills = commands.add_parser("skills", help="Manage the personal skill set")
    skill_commands = skills.add_subparsers(dest="action", required=True)
    sync = skill_commands.add_parser("sync", help="Install the skill pinned in a profile")
    sync.add_argument("--profile", type=Path, required=True)
    args = parser.parse_args()

    try:
        selection = read_profile(args.profile)
        destination, sha = sync_skill(selection, Path.home())
    except (SyncError, OSError, RuntimeError) as error:
        print(f"ai-harness: {error}", file=sys.stderr)
        return 1
    print(f"Installed {destination.name} at {destination} (commit {sha})")
    return 0
