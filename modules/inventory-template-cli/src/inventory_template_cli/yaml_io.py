import io
import os
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import YAMLError
from ruamel.yaml.scalarstring import DoubleQuotedScalarString, LiteralScalarString

from inventory_template_cli.models import ENVGENE_NULL_VALUE, ItemStep, child_at, find_item, identity_key, is_keyed_list

_SAFE_YAML = YAML(typ="safe", pure=True)


def _round_trip_yaml() -> YAML:
    yaml = YAML()
    yaml.preserve_quotes = True
    yaml.width = 200
    yaml.indent(mapping=2, sequence=4, offset=2)
    yaml.representer.add_representer(type(None),
                                     lambda self, _: self.represent_scalar("tag:yaml.org,2002:null", "null"))
    return yaml


def read_plain(path: Path) -> dict:
    try:
        content = _SAFE_YAML.load(Path(path).read_text(encoding="utf-8"))
    except (OSError, YAMLError) as e:
        raise ValueError(f"{path} is not valid YAML: {e}") from e
    if content is None:
        return {}
    if not isinstance(content, dict):
        raise ValueError(f"{path}: root of the file must be a map")
    return content


def load_round_trip(text: str) -> CommentedMap:
    content = _round_trip_yaml().load(text)
    return content if content is not None else CommentedMap()


def dump(data: Any) -> str:
    buffer = io.StringIO()
    _round_trip_yaml().dump(data, buffer)
    return buffer.getvalue()


def write_text(path: Path, text: str, crlf: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\r\n" if crlf else "\n") as f:
        f.write(text)


def quote_strings(data: Any) -> None:
    if not isinstance(data, (dict, list)):
        return
    items = data.items() if isinstance(data, dict) else enumerate(data)
    for key, value in list(items):
        if isinstance(value, str) and "\n" in value:
            data[key] = LiteralScalarString(value)
        elif isinstance(value, str) and not isinstance(value, DoubleQuotedScalarString):
            data[key] = DoubleQuotedScalarString(value)
        else:
            quote_strings(value)


def to_commented(data: Any) -> Any:
    if isinstance(data, dict):
        result = CommentedMap()
        for key, value in data.items():
            result[key] = to_commented(value)
        return result
    if isinstance(data, list):
        return CommentedSeq(to_commented(item) for item in data)
    return data


def comment_above(data: CommentedMap, key: Any, text: str, column: int) -> None:
    lines = [line.rstrip() for line in str(text).strip().splitlines()]
    data.yaml_set_comment_before_after_key(key, before="\n".join(lines), indent=column)


def add_descriptions(content: CommentedMap, descriptions: dict[tuple[str, ...], str], column: int) -> None:
    for path, text in descriptions.items():
        parent = content
        for key in path[:-1]:
            parent = child_at(parent, key)
        if isinstance(parent, CommentedMap) and path[-1] in parent:
            comment_above(parent, path[-1], text, column + _indent(path))


def _indent(path: tuple[str, ...]) -> int:
    indent = 0
    for previous, step in zip(path, path[1:]):
        if isinstance(step, ItemStep):
            indent += 4
        elif not isinstance(previous, ItemStep):
            indent += 2
    return indent


def merge_into(target: dict, patch: dict) -> dict:
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            merge_into(target[key], value)
        elif is_keyed_list(value) and isinstance(target.get(key), list):
            for patch_item in value:
                current = find_item(target[key], patch_item[identity_key(patch_item)])
                if current is None:
                    target[key].append(patch_item)
                else:
                    merge_into(current, patch_item)
        else:
            target[key] = value
    return target


def find_yaml_file(dir_path: Path, name: str) -> Path | None:
    if not dir_path.is_dir():
        return None
    for root, _, files in os.walk(dir_path):
        for file_name in files:
            if file_name.endswith((".yml", ".yaml")) and Path(file_name).stem == name:
                return Path(root) / file_name
    return None


def find_yaml_files(dir_path: Path, name: str) -> list[Path]:
    if not dir_path.is_dir():
        return []
    return [Path(root) / file_name for root, _, files in os.walk(dir_path) for file_name in files
            if file_name.endswith((".yml", ".yaml")) and Path(file_name).stem == name]


def is_sops_encrypted(text: str) -> bool:
    return any(line.startswith("sops:") for line in text.splitlines())


def is_null_value(value: Any) -> bool:
    return isinstance(value, str) and value.lower() == ENVGENE_NULL_VALUE.lower()


def find_null_value_paths(data: Any, path: str = "") -> list[str]:
    if isinstance(data, dict):
        return [found for key, value in data.items()
                for found in find_null_value_paths(value, f"{path}.{key}" if path else str(key))]
    if isinstance(data, list):
        keyed = is_keyed_list(data)
        return [found for index, value in enumerate(data)
                for found in find_null_value_paths(
                    value, f"{path}[{value[identity_key(value)] if keyed else index}]")]
    return [path] if is_null_value(data) else []
