# Copyright (c) 2026 Kyle King
"""YAML loading and key-path access for previewed files."""

from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.error import MarkedYAMLError, YAMLError

from vcr_tui.preview.types import YAMLKey

_yaml = YAML()
_yaml.preserve_quotes = True


class LoadError(Exception):
    """A file that cannot be read or parsed, with a message naming file, line, and column."""

    def __init__(self, where: object, problem: object) -> None:
        """Join the location and the problem into one message."""
        super().__init__(f'{where}: {problem}')


def load_yaml(file_path: Path) -> Any:
    """Load a YAML document from disk.

    Raises:
        LoadError: when the file is unreadable, not UTF-8, or not valid YAML.
    """
    try:
        with file_path.open(encoding='utf-8') as f:
            return _yaml.load(f)
    except MarkedYAMLError as exc:
        mark = exc.problem_mark or exc.context_mark
        where = f'{file_path}:{mark.line + 1}:{mark.column + 1}' if mark else str(file_path)
        problem = exc.problem or exc.context or 'invalid YAML'
        raise LoadError(where, problem) from exc
    except YAMLError as exc:
        raise LoadError(file_path, exc) from exc
    except UnicodeDecodeError as exc:
        raise LoadError(file_path, f'not valid UTF-8 (byte offset {exc.start})') from exc
    except OSError as exc:
        raise LoadError(file_path, exc.strerror or exc) from exc
    except ValueError as exc:
        raise LoadError(file_path, exc) from exc


def load_yaml_text(text: str) -> Any:
    """Load a YAML document from a string, such as a file's content at a git ref."""
    return _yaml.load(text)


def _extract_keys(data: Any, prefix: str = '', depth: int = 0) -> list[YAMLKey]:
    keys: list[YAMLKey] = []

    match data:
        case dict():
            for raw_key, value in data.items():
                key = str(raw_key)
                current_path = f'{prefix}.{key}' if prefix else key
                is_leaf = not isinstance(value, (dict, list))
                keys.append(
                    YAMLKey(
                        path=current_path,
                        display=key,
                        depth=depth,
                        is_leaf=is_leaf,
                    )
                )
                if isinstance(value, (dict, list)):
                    keys.extend(_extract_keys(value, current_path, depth + 1))

        case list():
            for i, item in enumerate(data):
                current_path = f'{prefix}[{i}]'
                is_leaf = not isinstance(item, (dict, list))
                keys.append(
                    YAMLKey(
                        path=current_path,
                        display=f'[{i}]',
                        depth=depth,
                        is_leaf=is_leaf,
                    )
                )
                if isinstance(item, (dict, list)):
                    keys.extend(_extract_keys(item, current_path, depth + 1))

    return keys


def get_yaml_keys(file_path: Path) -> list[YAMLKey]:
    """List every selectable key in the file, parents before children."""
    data = load_yaml(file_path)
    return _extract_keys(data)


def get_value_at_path(data: Any, path: str) -> Any:
    """Resolve a dotted key path against loaded YAML data."""
    if not path or path == '.':
        return data

    parts = _parse_path(path)
    current = data

    for part in parts:
        match part:
            case int():
                if isinstance(current, list) and 0 <= part < len(current):
                    current = current[part]
                else:
                    return None
            case str():
                if isinstance(current, dict) and part in current:
                    current = current[part]
                else:
                    return None

    return current


def _parse_path(path: str) -> list[str | int]:
    parts: list[str | int] = []
    current = ''
    i = 0

    while i < len(path):
        char = path[i]
        match char:
            case '.':
                if current:
                    parts.append(current)
                    current = ''
            case '[':
                if current:
                    parts.append(current)
                    current = ''
                end = path.index(']', i)
                index_str = path[i + 1 : end]
                parts.append(int(index_str))
                i = end
            case _:
                current += char
        i += 1

    if current:
        parts.append(current)

    return parts
