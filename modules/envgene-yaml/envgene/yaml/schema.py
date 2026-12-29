"""JSON schema loading and validation of YAML data; sorting and beautifying YAML by a schema."""
import os
from functools import lru_cache
from pathlib import Path
from typing import OrderedDict

import jschon
import jschon_tools
import jsonschema
from jsonschema import RefResolver

from envgene.common.logging import logger
from envgene.files.json import openJson
from envgene.files.ops import getRelPath
from envgene.yaml.comments import normalize_comments
from envgene.yaml.io import (addHeaderToYaml, alignYamlFileComments, make_quotes_for_all_strings,
                             make_quotes_for_strings, openYaml, write_yaml_file)


@lru_cache(maxsize=None)
def load_schema(schema_path: str) -> dict:
    return openJson(schema_path)


def get_schema(schema_name: str, schemas_dir=None) -> dict:
    if not schema_name or Path(schema_name).name != schema_name or "/" in schema_name or "\\" in schema_name:
        raise ValueError(f"Schema name must be a filename: {schema_name!r}")

    schemas_dir = schemas_dir or os.getenv("JSON_SCHEMAS_DIR", "/schemas")
    schema_path = Path(schemas_dir) / schema_name
    if schema_path.is_file():
        return load_schema(str(schema_path.resolve()))
    raise FileNotFoundError(f"Schema '{schema_name}' was not found in '{schemas_dir}'")


@lru_cache(maxsize=None)
def get_schema_validator(schema_path: str, schemas_dir=None):
    schema = load_schema(schema_path)
    cls = jsonschema.validators.validator_for(schema)
    cls.check_schema(schema)
    base_uri = Path(schemas_dir or Path(schema_path).parent).resolve().as_uri() + "/"
    return cls(schema, resolver=RefResolver(base_uri=base_uri, referrer=schema))


def sort_yaml_by_schema_file(yaml_data, schema_path, remove_additional_props, validate=True):
    schema_data = load_schema(str(schema_path))
    if validate:
        logger.debug(f'Checking yaml with schema: {schema_path}')
        error = jsonschema.exceptions.best_match(get_schema_validator(str(schema_path)).iter_errors(yaml_data))
        if error is not None:
            raise error
    sort_data = jschon_tools.process_json_doc(
        schema_data=schema_data,
        doc_data=yaml_data,
        sort=True,
        remove_additional_props=remove_additional_props
    )
    return sort_data



def validate_yaml_by_scheme_or_fail(yaml_file_path: str = None, schema_file_path: str = None,
                                    input_yaml_content: dict = None, schemas_dir=None, schema_name: str = None):
    if schema_file_path and schema_name:
        raise ValueError("Specify either schema_file_path or schema_name, not both")

    yaml_content = openYaml(yaml_file_path) if yaml_file_path else input_yaml_content
    if schema_name:
        get_schema(schema_name, schemas_dir)
        schemas_dir = schemas_dir or os.getenv("JSON_SCHEMAS_DIR", "/schemas")
        schema_file_path = Path(schemas_dir) / schema_name

    validator = get_schema_validator(
        str(Path(schema_file_path).resolve()),
        str(Path(schemas_dir).resolve()) if schemas_dir else None,
    )
    errors = sorted(validator.iter_errors(yaml_content), key=lambda e: e.path)
    if len(errors) > 0:
        if yaml_file_path:
            rel_path = getRelPath(yaml_file_path)
            logger.error(f"Validation of {rel_path} file has failed")
        for err in errors:
            log_jsonschema_validation_error(err)
        raise ValueError("Validation failed") from None


def validate_yaml_data_by_schema(data, schema, cls=None, *args, **kwargs):
    if cls is None:
        cls = jsonschema.validators.validator_for(schema)
    cls.check_schema(schema)
    validator = cls(schema, *args, **kwargs)
    errors = sorted(validator.iter_errors(data), key=lambda e: e.path)
    return errors


def log_jsonschema_validation_error(error: jsonschema.ValidationError) -> None:
    key_path = '.'.join(str(index) for index in error.absolute_path)
    if isinstance(error.instance, OrderedDict):
        error.instance = convert_ordereddict_to_dict(error.instance)
    if error.validator == "type":
        logger.error(f"Attribute {key_path} has value {error.instance}")
        logger.error(f"Value of type {error.validator_value} is expected instead")
    elif error.validator == "required":
        message = error.message
        if key_path:
            message = f"{message} at '{key_path}' property"
        logger.error(message)
    else:
        logger.error(error.message)
    logger.error(f"\n")


def convert_ordereddict_to_dict(obj):
    if isinstance(obj, OrderedDict):
        return {k: convert_ordereddict_to_dict(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_ordereddict_to_dict(i) for i in obj]
    else:
        return obj



def _resolve_ref(root, schema):
    if not isinstance(schema, dict) or "$ref" not in schema:
        return schema if isinstance(schema, dict) else {}
    ref = schema["$ref"]
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return schema
    node = root
    for raw in ref[2:].split("/"):
        part = raw.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or part not in node:
            return schema
        node = node[part]
    return _resolve_ref(root, node)


def _flatten_schema(root, schema, seen=None):
    seen = set() if seen is None else seen
    schema = _resolve_ref(root, schema)
    marker = id(schema)
    if marker in seen:
        return
    seen.add(marker)
    yield schema
    for key in ("allOf", "anyOf", "oneOf"):
        for subschema in schema.get(key) or []:
            yield from _flatten_schema(root, subschema, seen)
    for key in ("then", "else"):
        branch = schema.get(key)
        if isinstance(branch, dict):
            yield from _flatten_schema(root, branch, seen)


def _property_order(schemas):
    order = []
    for schema in schemas:
        for name in schema.get("properties") or {}:
            if name not in order:
                order.append(name)
    return order


def _child_schemas(root, schemas, key):
    children = []
    known = False
    for schema in schemas:
        properties = schema.get("properties") or {}
        if key in properties:
            known = True
            children.extend(_flatten_schema(root, properties[key]))
    if known:
        return children
    for schema in schemas:
        extra = schema.get("additionalProperties")
        if isinstance(extra, dict):
            children.extend(_flatten_schema(root, extra))
    return children


def _item_schemas(root, schemas):
    children = []
    for schema in schemas:
        items = schema.get("items")
        if isinstance(items, dict):
            children.extend(_flatten_schema(root, items))
    return children


def _sort_by_schema_shape(node, root, schemas):
    if isinstance(node, dict):
        order = {name: index for index, name in enumerate(_property_order(schemas))}
        pairs = [
            (key, _sort_by_schema_shape(value, root, _child_schemas(root, schemas, key)))
            for key, value in node.items()
        ]
        pairs.sort(key=lambda pair: (0, order[pair[0]]) if pair[0] in order else (1, pair[0]))
        copied = node.copy()
        copied.clear()
        copied.update(pairs)
        return copied
    if isinstance(node, list):
        return [_sort_by_schema_shape(item, root, _item_schemas(root, schemas)) for item in node]
    return node


def sortYaml(yaml_data, schema_path, remove_additional_props, validate=True):
    schema_name = str(schema_path)
    is_path = isinstance(schema_path, Path) or "/" in schema_name or "\\" in schema_name
    schema_data = load_schema(schema_name) if is_path else get_schema(schema_name)
    if not validate:
        return _sort_by_schema_shape(yaml_data, schema_data, list(_flatten_schema(schema_data, schema_data)))
    validate_yaml_by_scheme_or_fail(
        input_yaml_content=yaml_data,
        schema_file_path=schema_name if is_path else None,
        schema_name=None if is_path else schema_name,
    )
    return jschon_tools.process_json_doc(
        schema_data=schema_data,
        doc_data=yaml_data,
        sort=True,
        remove_additional_props=remove_additional_props,
    )


def beautifyYaml(file_path, schema_path="", header_text="", allign_comments=False, wrap_all_strings=False,
                 remove_additional_props=False, validate=True):
    logger.info(f'Beautifying yaml: {file_path} with schema: {schema_path}')
    yamlData = openYaml(file_path)
    if schema_path:
        yamlData = sortYaml(yamlData, schema_path, remove_additional_props, validate)
    if wrap_all_strings:
        make_quotes_for_all_strings(yamlData)
    else:
        make_quotes_for_strings(yamlData)

    normalize_comments(yamlData)
    write_yaml_file(file_path, yamlData)
    addHeaderToYaml(file_path, header_text)
    if allign_comments:
        alignYamlFileComments(file_path)



jschon.create_catalog('2020-12')
