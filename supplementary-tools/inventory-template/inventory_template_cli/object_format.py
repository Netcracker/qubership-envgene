import json
from functools import cache
from pathlib import Path

from jsonschema import Draft7Validator

from inventory_template_cli.models import identity_key

PARAM_SET_SCHEMA_PATH = Path(__file__).resolve().parent / "schemas" / "paramset.schema.json"


@cache
def _param_set_validator() -> Draft7Validator:
    return Draft7Validator(json.loads(PARAM_SET_SCHEMA_PATH.read_text(encoding="utf-8")))


def param_set_problems(content: dict, file_name: str) -> list[str]:
    problems = []
    for error in sorted(_param_set_validator().iter_errors(content), key=lambda e: list(e.absolute_path)):
        location = ".".join(str(part) for part in error.absolute_path) or "<root>"
        problems.append(f"does not match the ParameterSet format at '{location}': {error.message}")
    if content.get("name") != file_name:
        problems.append(f"'name' is '{content.get('name')}', but the EnvGene build expects the file name "
                        f"'{file_name}'")
    return problems


def duplicate_applications(content: dict) -> list[str]:
    applications = content.get("applications")
    names = [item[identity_key(item)] for item in applications if identity_key(item)] \
        if isinstance(applications, list) else []
    return sorted({name for name in names if names.count(name) > 1})
