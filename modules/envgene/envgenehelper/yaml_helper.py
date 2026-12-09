"""Facade. Code moved to envgene.yaml.*, and to envgene.core.models.registry; do not use in new code."""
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

from envgene.common.logging import logger  # noqa: F401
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
from envgene.core.models.registry import merge_dict_key_with_comment, set_nested_yaml_attribute, store_value_to_yaml  # noqa: F401
