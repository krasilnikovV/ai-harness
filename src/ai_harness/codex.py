import os
import stat
from dataclasses import dataclass
from pathlib import Path


REMOTE_MARKETPLACES = (
    "openai-curated-remote",
    "created-by-me-remote",
    "workspace-directory",
    "workspace-shared-with-me",
    "workspace-shared-with-me-private",
    "workspace-shared-with-me-unlisted",
)


class CodexPlanError(Exception):
    pass


@dataclass(frozen=True)
class DisablePluginsPlan:
    config_path: Path
    features: tuple[tuple[str, bool], ...]
    package_paths: tuple[Path, ...]


def _is_cache_directory(path: Path) -> bool:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return False
    if not stat.S_ISDIR(mode):
        raise CodexPlanError(f"{path}: expected a directory without a symbolic link")
    return True


def _find_packages(codex_home: Path) -> tuple[Path, ...]:
    plugins = codex_home / "plugins"
    cache = plugins / "cache"
    if not _is_cache_directory(plugins) or not _is_cache_directory(cache):
        return ()

    packages = []
    for name in REMOTE_MARKETPLACES:
        marketplace = cache / name
        if not _is_cache_directory(marketplace):
            continue
        try:
            with os.scandir(marketplace) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        packages.append(Path(entry.path))
        except OSError as error:
            raise CodexPlanError(f"{error.filename or marketplace}: {error.strerror}") from error
    return tuple(sorted(packages))


def plan_disable_plugins(home: Path, codex_home_override: str | None) -> DisablePluginsPlan:
    directory = Path(codex_home_override).expanduser() if codex_home_override else home / ".codex"
    codex_home = directory.resolve()
    return DisablePluginsPlan(
        config_path=codex_home / "config.toml",
        features=(("apps", False), ("plugins", False)),
        package_paths=_find_packages(codex_home),
    )
