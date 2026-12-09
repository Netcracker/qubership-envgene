"""Facade. Code moved to envgene.yaml.io, envgene.yaml.comments and envgene.yaml.schema; do not use in new code.
store_value_to_yaml, set_nested_yaml_attribute and merge_dict_key_with_comment still live here: they need models."""
import copy  # noqa: F401
import json  # noqa: F401
import os  # noqa: F401
import pathlib  # noqa: F401
import threading  # noqa: F401
from pathlib import Path  # noqa: F401
from typing import OrderedDict  # noqa: F401

import jschon  # noqa: F401
import jschon_tools  # noqa: F401
import ruyaml  # noqa: F401
import yaml as pyyaml  # noqa: F401
from jsonschema import RefResolver  # noqa: F401
from ruyaml import CommentedMap, CommentedSeq  # noqa: F401
from ruyaml.scalarstring import DoubleQuotedScalarString  # noqa: F401

from envgene.common.logging import logger
from envgene.files.json import openJson  # noqa: F401
from envgene.files.ops import check_dir_exists, findFiles, openFileAsString, writeToFile  # noqa: F401
from envgene.yaml.comments import (alignYamlComments, copy_comment_by_key, deleteCommentByKey,  # noqa: F401
                                   normalize_comments, remove_empty_list_comments)
from envgene.yaml.io import (addHeaderToYaml, alignYamlFileComments, convert_dict_to_yaml,  # noqa: F401
                             copy_yaml_and_remove_empty_dicts, create_yaml_processor, dumpYamlToStr, empty_yaml,
                             ensure_nested_attr_exists, ensure_nested_attr_parents_exist, findAllYamlsInDir, findYamls,
                             find_files_by_basename, find_yaml_file, get_empty_yaml,
                             get_nested_yaml_attribute_or_fail, get_or_create_nested_yaml_attribute, load_json_or_yaml,
                             make_quotes_for_all_strings, make_quotes_for_strings, mergeYamlInDir,
                             merge_yaml_into_target, openYaml, primitiveTypes, readYaml, safe_yaml, yaml,
                             yaml_from_string)
from envgene.yaml.schema import (beautifyYaml, get_schema, load_schema, sortYaml,  # noqa: F401
                                 validate_yaml_by_scheme_or_fail, validate_yaml_data_by_schema)
from .models import YamlBacked


def set_nested_yaml_attribute(yaml_content, attribute_str, value, comment="", is_overwriting=True):
    if value is None:
        return
    yaml_content, attribute = ensure_nested_attr_parents_exist(yaml_content, attribute_str)
    if attribute not in yaml_content:
        store_value_to_yaml(yaml_content, attribute, value, comment)
        logger.debug(f'Attribute {attribute_str} is set to {value}')
    elif is_overwriting:
        old_value = yaml_content[attribute]
        store_value_to_yaml(yaml_content, attribute, value, comment)
        logger.debug(f'Attribute {attribute_str} is changed to {value}. Old value was {old_value}')
    else:
        logger.debug(f'Setting {attribute_str} is skipped. Attribute already exists and is_overwriting is set to False')


def store_value_to_yaml(yamlContent, key, value, comment=""):
    logger.debug(f"Updating key {key} with value {value} in yaml")
    if isinstance(yamlContent, YamlBacked):
        yamlContent.store_value(key, value, comment)
        return
    if key in yamlContent:
        deleteCommentByKey(yamlContent, key)
        del yamlContent[key]
    yamlContent[key] = value
    if comment:
        yamlContent.insert(1, key, value, comment)
    else:
        yamlContent.insert(1, key, value)


def merge_dict_key_with_comment(targetKey, targetYaml, sourceKey, sourceYaml, comment=""):
    if sourceKey in sourceYaml:
        deleteCommentByKey(targetYaml, targetKey)
        deleteCommentByKey(sourceYaml, sourceKey)
        store_value_to_yaml(targetYaml, targetKey, sourceYaml[sourceKey], comment)
