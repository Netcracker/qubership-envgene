from dataclasses import dataclass, field
from pathlib import Path

from inventory_template_cli.models import (ENV_DEFINITION_BLOCK, OBJECT_TYPES, Action, InventoryObjectType,
                                           Diagnostics, Place, env_definition_path, relative)
from inventory_template_cli.yaml_io import (add_descriptions, dump, is_sops_encrypted, load_round_trip, merge_into,
                                            quote_strings, to_commented, write_text)


@dataclass(frozen=True)
class _Target:
    action: Action
    path: Path
    content: dict
    obj_type: InventoryObjectType | None
    descriptions: dict = field(default_factory=dict)

    @property
    def is_credentials(self) -> bool:
        return self.obj_type is not None and self.obj_type.is_credentials


def apply_content(content: dict, repo: Path, env_dir: Path, diagnostics: Diagnostics,
                  descriptions: dict | None = None) -> list[Path]:
    targets = _targets(content, env_dir, descriptions or {})
    _check(targets, repo, diagnostics)

    written = []
    for target in targets:
        crlf = target.action is Action.MERGE and b"\r\n" in target.path.read_bytes()
        write_text(target.path, _render(target), crlf)
        written.append(target.path)
    return written


def _targets(content: dict, env_dir: Path, descriptions: dict) -> list[_Target]:
    targets = []
    env_def = content.get(ENV_DEFINITION_BLOCK)
    if env_def:
        targets.append(_Target(Action(env_def["action"]), env_definition_path(env_dir), env_def["content"], None,
                               descriptions.get((ENV_DEFINITION_BLOCK, None), {})))
    for obj_type in OBJECT_TYPES:
        for entry in content.get(obj_type.block) or []:
            path = (Path(entry["path"]) if "path" in entry
                    else obj_type.target_path(env_dir, Place(entry["place"]), entry["name"]))
            targets.append(_Target(Action(entry["action"]), path, entry["content"], obj_type,
                                   descriptions.get((obj_type.block, entry["name"]), {})))
    return targets


def _check(targets: list[_Target], repo: Path, diagnostics: Diagnostics) -> None:
    for target in targets:
        if target.action is Action.MERGE and target.is_credentials and _is_sops_encrypted(target.path):
            diagnostics.error(f"cannot merge into {relative(target.path, repo)}: the file is encrypted with SOPS, "
                              f"decrypt it first")
    diagnostics.raise_if_errors()


def _is_sops_encrypted(path: Path) -> bool:
    return path.is_file() and is_sops_encrypted(path.read_text(encoding="utf-8"))


def _render(target: _Target) -> str:
    content = to_commented(target.content)
    quote_strings(content)
    if target.action is Action.MERGE:
        content = merge_into(load_round_trip(target.path.read_text(encoding="utf-8")), content)
    add_descriptions(content, target.descriptions, 0)
    return dump(content)
