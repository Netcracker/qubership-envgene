"""Facade. Code moved to envgene.common.collections and envgene.yaml.io; do not use in new code."""
from envgene.common.collections import (compare_dicts, dict_merge, get_merged_param_value, is_primitive,  # noqa: F401
                                        merge_lists, primitives)
from envgene.common.params import split_multi_value_param  # noqa: F401
from envgene.yaml.io import dump_as_yaml_format  # noqa: F401
