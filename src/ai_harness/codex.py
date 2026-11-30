import os
import shutil
import stat
import tempfile
from collections.abc import MutableMapping
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

import tomlkit
from tomlkit.exceptions import TOMLKitError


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


def _update_config(plan: DisablePluginsPlan) -> None:
    config = plan.config_path
    try:
        if config.is_symlink():
            config = config.resolve(strict=True)

        try:
            mode = config.stat().st_mode
        except FileNotFoundError:
            mode = None

        if mode is None:
            document = tomlkit.document()
        else:
            if not stat.S_ISREG(mode):
                raise CodexPlanError(f"{config}: expected a regular file")
            document = tomlkit.parse(config.read_bytes().decode("utf-8"))

        if "features" not in document:
            document["features"] = tomlkit.table()
        features = document["features"]
        if not isinstance(features, MutableMapping):
            raise CodexPlanError(f"{config}: features must be a TOML table")
        changes = [(key, value) for key, value in plan.features if features.get(key) is not value]
        if not changes:
            return
        for key, value in changes:
            features[key] = value

        config.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=config.parent, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(tomlkit.dumps(document).encode("utf-8"))
                stream.flush()
                if mode is not None:
                    os.fchmod(stream.fileno(), stat.S_IMODE(mode))
                os.fsync(stream.fileno())
            os.replace(temporary, config)
            temporary = None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    except (OSError, RuntimeError, TOMLKitError, UnicodeError) as error:
        raise CodexPlanError(f"{config}: {error}") from error


def _remove_package(package: Path) -> bool:
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        with ExitStack() as opened:
            parent_fd = os.open(package.anchor, flags)
            opened.callback(os.close, parent_fd)
            for name in package.parent.parts[1:]:
                try:
                    parent_fd = os.open(name, flags, dir_fd=parent_fd)
                except FileNotFoundError:
                    return False
                opened.callback(os.close, parent_fd)

            try:
                shutil.rmtree(package.name, dir_fd=parent_fd)
            except FileNotFoundError:
                try:
                    os.stat(package.name, dir_fd=parent_fd, follow_symlinks=False)
                except FileNotFoundError:
                    return False
                raise
    except OSError as error:
        raise CodexPlanError(f"{package}: {error}") from error
    return True


def apply_disable_plugins(plan: DisablePluginsPlan) -> int:
    _update_config(plan)
    return sum(_remove_package(package) for package in plan.package_paths)
