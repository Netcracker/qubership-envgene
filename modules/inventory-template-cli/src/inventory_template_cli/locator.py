from dataclasses import dataclass
from pathlib import Path

from inventory_template_cli.models import LEVELS, InventoryObjectType, ObjectRef, Place, level_dir
from inventory_template_cli.yaml_io import find_yaml_file, find_yaml_files


@dataclass(frozen=True)
class FoundObject:
    place: Place
    path: Path


def _build_search_dirs(env_dir: Path, obj_type: InventoryObjectType) -> list[tuple[Place, Path]]:
    dirs = [(place, level_dir(env_dir, place) / name) for place in LEVELS for name in obj_type.lookup_dirs]
    if obj_type.lookup_in_inventory_dir:
        dirs.append((Place.ENV, level_dir(env_dir, Place.ENV)))
    return dirs


def find_object(env_dir: Path, ref: ObjectRef) -> FoundObject | None:
    for place, search_dir in _build_search_dirs(env_dir, ref.obj_type):
        found = find_yaml_file(search_dir, ref.name)
        if found:
            return FoundObject(place, found)
    return None


def find_copies(env_dir: Path, ref: ObjectRef) -> list[Path]:
    dirs = [search_dir for _, search_dir in _build_search_dirs(env_dir, ref.obj_type)]
    for name in ref.obj_type.unread_dirs:
        dirs += [env_dir / name] + [level_dir(env_dir, place) / name for place in LEVELS]
    copies: list[Path] = []
    for search_dir in dirs:
        for path in find_yaml_files(search_dir, ref.name):
            if path not in copies:
                copies.append(path)
    return copies
