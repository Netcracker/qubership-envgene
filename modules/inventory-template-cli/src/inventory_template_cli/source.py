from dataclasses import dataclass
from pathlib import Path

from inventory_template_cli.export_rules import ExportSchema
from inventory_template_cli.locator import find_copies, find_object
from inventory_template_cli.models import Diagnostics, EnvLocation, ObjectRef, Place, env_definition_path, relative
from inventory_template_cli.references import collect_references
from inventory_template_cli.yaml_io import read_plain


@dataclass(frozen=True)
class SourceObject:
    ref: ObjectRef
    place: Place
    path: Path
    content: dict


@dataclass(frozen=True)
class SourceEnvironment:
    env_definition_path: Path
    env_definition: dict
    objects: list[SourceObject]


def read_source_environment(source_env: EnvLocation, env_def_schema: ExportSchema,
                            diagnostics: Diagnostics) -> SourceEnvironment:
    env_dir = source_env.env_dir
    env_def_path = env_definition_path(env_dir)
    if not env_def_path.is_file():
        diagnostics.error(f"environment {source_env} not found: {env_def_path} does not exist")
        diagnostics.raise_if_errors()
    try:
        env_definition = read_plain(env_def_path)
    except ValueError as e:
        diagnostics.error(str(e))
        diagnostics.raise_if_errors()

    objects: list[SourceObject] = []
    for ref in collect_references(env_definition, env_def_schema.rule_for):
        found = find_object(env_dir, ref)
        if found is None:
            diagnostics.error(f"{ref} is referenced in env_definition.yml but not found in the repository")
            continue
        others = [path for path in find_copies(env_dir, ref) if path.resolve() != found.path.resolve()]
        if others:
            diagnostics.warning(f"{ref}: taken from {relative(found.path, source_env.repo)}, the file that the "
                                f"EnvGene build reads; other copies are ignored: "
                                f"{', '.join(relative(path, source_env.repo) for path in others)}")
        try:
            objects.append(SourceObject(ref, found.place, found.path, read_plain(found.path)))
        except ValueError as e:
            diagnostics.error(str(e))
    return SourceEnvironment(env_def_path, env_definition, objects)
