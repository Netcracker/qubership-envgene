"""YAML reading and writing, ruyaml processors, string quoting, nested attributes, merge, file search."""
import copy
import os
import pathlib
import threading
from io import StringIO
from pathlib import Path
from pprint import pformat
from typing import Callable

import ruamel.yaml
import ruyaml
import yaml as pyyaml
from ruyaml import CommentedMap
from ruyaml.scalarstring import DoubleQuotedScalarString, LiteralScalarString

from envgene.common.collections import _convert_enums
from envgene.common.logging import logger
from envgene.files.ops import check_dir_exists, check_file_exists, findFiles, openFileAsString, writeToFile
from envgene.yaml.comments import alignYamlComments, copy_comment_by_key, deleteCommentByKey, \
    remove_empty_list_comments


def get_empty_yaml():
    return ruyaml.CommentedMap()


def openYaml(filePath, safe_load=False, default_yaml: Callable = get_empty_yaml, allow_default=False):
    if allow_default and not check_file_exists(filePath):
        logger.info(f'{filePath} not found. Returning default value')
        return default_yaml()

    logger.debug(f"Open yaml file: {filePath}")
    with open(filePath, 'r') as f:
        resultYaml = readYaml(f.read(), safe_load, context=f"File: {filePath}")
    return resultYaml


def readYaml(text, safe_load=False, context=None) -> CommentedMap:
    if text is None:
        resultYaml = None
    elif safe_load:
        resultYaml = safe_yaml.load(text)
    else:
        resultYaml = yaml.load(text)

    if not resultYaml:
        logger.warning(f"Failed to read yaml. Returning empty dictionary. Context: {context}")
        return get_empty_yaml()
    return resultYaml


def make_quotes_for_strings(yaml_data):
    if isinstance(yaml_data, (dict, list, set)):
        for k, v in (yaml_data.items() if isinstance(yaml_data, dict) else enumerate(yaml_data)):
            if isinstance(v, str) and not isinstance(v, DoubleQuotedScalarString) and not ("\n" in v):
                yaml_data[k] = DoubleQuotedScalarString(v)
            elif isinstance(v, DoubleQuotedScalarString) and ("\n" in v):
                yaml_data[k] = LiteralScalarString(v)
            else:
                make_quotes_for_strings(v)


def dumpYamlToStr(content):
    buffer = StringIO()
    yaml.dump(content, buffer)
    return buffer.getvalue()



def write_yaml_file(file_path, contents):
    file_path = Path(file_path)
    logger.info(f"Writing yaml to file: {file_path}")
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    remove_empty_list_comments(contents)
    with open(file_path, 'w+') as f:
        yaml.dump(contents, f)
    return


def ensure_nested_attr_parents_exist(yaml_content, attribute_str):
    keys = attribute_str.split('.')
    sub_content = yaml_content
    for key in keys[:-1]:
        if key not in sub_content:
            sub_content[key] = get_empty_yaml()
        sub_content = sub_content[key]
    last_key = keys[-1]
    return sub_content, last_key


def ensure_nested_attr_exists(yaml_content, attribute_str, default_value=None):
    sub_content, last_key = ensure_nested_attr_parents_exist(yaml_content, attribute_str)
    if not last_key in sub_content:
        sub_content[last_key] = default_value
    return sub_content, last_key


def get_or_create_nested_yaml_attribute(yaml_content, attribute_str, default_value=None):
    yaml_content, key = ensure_nested_attr_exists(yaml_content, attribute_str, default_value)
    return yaml_content[key]


def create_yaml_processor(is_safe=False) -> ruyaml.main.YAML | ruamel.yaml.YAML:
    def _null_representer(self: ruyaml.representer.BaseRepresenter, data: None) -> ruyaml.Any:
        return self.represent_scalar('tag:yaml.org,2002:null', 'null')

    if is_safe:
        return ruamel.yaml.YAML(typ='safe', pure=False)
    yaml = ruyaml.main.YAML()
    yaml.preserve_quotes = True
    yaml.width = 200
    yaml.indent(mapping=2, sequence=4, offset=2)
    yaml.Representer.add_representer(type(None), _null_representer)
    return yaml


class _ThreadLocalYaml:
    def __init__(self, is_safe: bool = False):
        self.is_safe = is_safe
        self._local = threading.local()

    def _get_instance(self):
        attr = "safe_yaml" if self.is_safe else "yaml"
        if not hasattr(self._local, attr):
            setattr(self._local, attr, create_yaml_processor(self.is_safe))
        return getattr(self._local, attr)

    def __getattr__(self, name):
        return getattr(self._get_instance(), name)



def convert_dict_to_yaml(d):
    if isinstance(d, ruyaml.CommentedMap):
        return d
    return ruyaml.CommentedMap(d)


def addHeaderToYaml(file_path: str, header_text: str):
    if (header_text):
        logger.debug(f'Adding header {header_text} to yaml: {file_path}')
        file_contents = openFileAsString(file_path)
        if not file_contents or file_contents[0] != "#":
            comment_text = "# " + header_text.replace("\n", "\n# ")
            writeToFile(file_path, comment_text + "\n" + file_contents)


def alignYamlFileComments(file_path):
    logger.debug(f'Alligning comments yaml: {file_path}')
    yamlData = openYaml(file_path)
    alignYamlComments(yamlData, 0)
    write_yaml_file(file_path, yamlData)


def get_nested_yaml_attribute_or_fail(yaml_content, attribute_str):
    keys = attribute_str.split('.')
    sub_content = yaml_content
    for key in keys:
        if not isinstance(sub_content, dict):
            raise ValueError(f"Failed to find attribute '{attribute_str}', key '{key}' is not a dictionary")
        if key not in sub_content:
            raise ValueError(f"Failed to find attribute '{attribute_str}', key '{key}' doesn't exist")
        sub_content = sub_content[key]
    return sub_content


primitiveTypes = (int, str, bool, float)


def merge_yaml_into_target(yaml_content, target_attribute_str, source_yaml, overwrite_existing_values=True,
                           overwrite_existing_comments=True):
    if source_yaml is None:
        return
    source_yaml = convert_dict_to_yaml(source_yaml)

    if target_attribute_str != '':
        yaml_content, last_key = ensure_nested_attr_exists(yaml_content, target_attribute_str, get_empty_yaml())
        target_yaml = yaml_content[last_key]
    else:
        target_yaml = yaml_content

    for k, v in source_yaml.items():
        if k not in target_yaml:
            target_yaml[k] = v
            copy_comment_by_key(target_yaml, source_yaml, k)
            continue

        if overwrite_existing_comments:
            copy_comment_by_key(target_yaml, source_yaml, k)

        if isinstance(target_yaml[k], dict) and isinstance(v, dict):
            merge_yaml_into_target(target_yaml[k], "", v, overwrite_existing_values, overwrite_existing_comments)
        elif isinstance(target_yaml[k], list) and isinstance(v, list):
            target_yaml[k].extend(v_el for v_el in v if v_el not in target_yaml[k] and (
                    isinstance(v_el, primitiveTypes) or isinstance(v_el, list)))
            src_dicts = {}
            for v_k, v_el in enumerate(v):
                if isinstance(v_el, dict):
                    src_dicts.update({v_k: v_el})
            for t_k, t_el in enumerate(target_yaml[k]):
                if not isinstance(t_el, dict):
                    continue
                if not t_k in src_dicts:
                    continue
                merge = False
                for t_el_k in t_el.keys():
                    if t_el_k in src_dicts[t_k].keys():
                        merge = True
                        break
                if merge:
                    target_yaml[k][t_k] = merge_yaml_into_target(t_el, '', src_dicts[t_k], overwrite_existing_values,
                                                                 overwrite_existing_comments)
                    del src_dicts[k]
            for _, src_dicts_el in src_dicts.items():
                target_yaml[k].append(src_dicts_el)
        elif overwrite_existing_values:
            target_yaml[k] = v


def find_yaml_file(dir_path: Path, search_name: str, recursively: bool = False) -> Path | None:
    if not dir_path.exists():
        return None

    if recursively:
        for root, _, files in os.walk(dir_path):
            for f in files:
                if f.endswith((".yml", ".yaml")):
                    if Path(f).stem == search_name:
                        return Path(root) / f
    else:
        for entry in os.scandir(dir_path):
            if entry.is_file() and entry.name.endswith((".yml", ".yaml")):
                if Path(entry.name).stem == search_name:
                    return Path(entry.path)

    return None


def findYamls(dir, pattern, notPattern="", additionalRegexpPattern="", additionalRegexpNotPattern=""):
    fileList = findAllYamlsInDir(dir)
    return findFiles(fileList, pattern, notPattern, additionalRegexpPattern, additionalRegexpNotPattern)


def findAllYamlsInDir(dir, recursively=True):
    result = []
    dirPointer = pathlib.Path(dir)
    if recursively:
        fileList     = list(dirPointer.rglob("*.yml"))
        fileListYaml = list(dirPointer.rglob("*.yaml"))
    else:
        fileList     = list(dirPointer.glob("*.yml"))
        fileListYaml = list(dirPointer.glob("*.yaml"))
    if len(fileListYaml) > 0:
        fileList = fileList + fileListYaml
    for f in fileList:
        result.append(str(f))
    return result


def mergeYamlInDir(dir_path):
    result = {}
    if check_dir_exists(dir_path):
        yamlList = findAllYamlsInDir(dir_path)
        for yamlPath in yamlList:
            result.update(openYaml(yamlPath))
    return result


def make_quotes_for_all_strings(yaml_data):
    if isinstance(yaml_data, (dict, list, set)):
        for k, v in (yaml_data.items() if isinstance(yaml_data, dict) else enumerate(yaml_data)):
            if isinstance(v, str) and not isinstance(v, DoubleQuotedScalarString):
                yaml_data[k] = DoubleQuotedScalarString(v)
            make_quotes_for_all_strings(v)


def copy_yaml_and_remove_empty_dicts(source_yaml):
    # copying yaml dict
    result = copy.deepcopy(source_yaml)
    # going to recursion for dict entities
    for key in result.keys():
        value = result[key]
        if isinstance(value, dict):
            result[key] = copy_yaml_and_remove_empty_dicts(value)
    # removing all empty keys
    empty_keys = [k for k, v in result.items() if v == {}]
    for k in empty_keys:
        del result[k]
    return result


def empty_yaml():
    result = yaml.load("{}")
    return result


def yaml_from_string(yaml_str):
    result = yaml.load(yaml_str)
    return result


def find_files_by_basename(path: str, extensions_priority: tuple[str] = ("yml", "yaml")) -> list[Path]:
    base_path = Path(path)
    found_files: list[Path] = []

    for ext in extensions_priority:
        candidate = base_path.with_suffix(f".{ext}")
        if candidate.exists():
            found_files.append(candidate)
    return found_files


def load_json_or_yaml(content: str):
    # TODO change to ruyaml
    data = pyyaml.safe_load(content)
    if isinstance(data, (dict, list)):
        return data
    return None



def dump_as_yaml_format(collection):
    converted = _convert_enums(collection)
    if converted and isinstance(converted, dict):
        stream = StringIO()
        yaml.dump(converted, stream)
        return stream.getvalue()
    return pformat(converted)



yaml = _ThreadLocalYaml(is_safe=False)
safe_yaml = _ThreadLocalYaml(is_safe=True)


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
    # A YamlBacked model (envgene-models) keeps its fields and YAML node in sync itself. Duck typing keeps
    # envgene-yaml free of a dependency on the models.
    store_value = getattr(yamlContent, "store_value", None)
    if callable(store_value):
        store_value(key, value, comment)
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
