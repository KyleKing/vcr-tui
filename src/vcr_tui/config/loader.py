# Copyright (c) 2026 Kyle King
"""Discovery and merging of layered TOML configuration files."""

import tomllib
from pathlib import Path
from typing import Any

import platformdirs

from vcr_tui.config.defaults import get_default_config
from vcr_tui.config.models import Config

CONFIG_NAMES = ('vcr-tui.toml', '.vcr-tui.toml')


class ConfigError(Exception):
    """A config file that cannot be read or does not describe valid channels."""

    def __init__(self, path: Path, problem: object) -> None:
        """Join the file and the problem into one message."""
        super().__init__(f'{path}: {problem}')


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open('rb') as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(path, exc) from exc
    except OSError as exc:
        raise ConfigError(path, exc.strerror or exc) from exc


def _find_config_files(start_path: Path) -> list[Path]:
    configs: list[Path] = []
    current = start_path.resolve()

    while current != current.parent:
        for name in CONFIG_NAMES:
            config_path = current / name
            if config_path.exists():
                configs.append(config_path)
                if _read_toml(config_path).get('root', False):
                    return configs
        current = current.parent

    return configs


def _load_config_file(path: Path) -> Config:
    try:
        return Config.from_dict(_read_toml(path))
    except (AttributeError, KeyError, TypeError) as exc:
        raise ConfigError(path, f'invalid channel definition ({exc!r})') from exc


def load_global_config() -> Config | None:
    """Load the user-level config file, if one exists."""
    config_dir = Path(platformdirs.user_config_dir('vcr-tui'))
    for name in CONFIG_NAMES:
        config_file = config_dir / name
        if config_file.exists():
            return _load_config_file(config_file)
    return None


def load_config(start_path: Path | None = None) -> Config:
    """Merge defaults, the global config, and local configs from innermost out."""
    if start_path is None:
        start_path = Path.cwd()

    config = get_default_config()

    if global_config := load_global_config():
        config = config.merge(global_config)

    local_configs = _find_config_files(start_path)
    for config_file in reversed(local_configs):
        local_config = _load_config_file(config_file)
        config = config.merge(local_config)

    return config
