"""Facade for envgene.common.params; compare_dicts still lives here."""
from envgene.common.logging import logger  # noqa: F401
from envgene.common.params import split_multi_value_param  # noqa: F401


DictPath = list[str | int]
def compare_dicts(source: dict, target: dict) -> tuple[list[DictPath], list[DictPath]]:
    diff_paths = []
    removed_paths = []
    path = []
    _compare_dicts_recurse(source, target, path, diff_paths, removed_paths)
    return diff_paths, removed_paths

def _compare_dicts_recurse(source: object, target: object, path: DictPath, diff_paths: list[DictPath], removed_paths: list[DictPath]) -> None:
    if isinstance(target, list) and isinstance(source, list):
        sl = len(source)
        tl = len(target)
        for i in range(max(sl,tl)):
            new_path = path + [i]
            if i >= sl:
                diff_paths.append(new_path.copy())
                continue
            if i >= tl:
                removed_paths.append(new_path.copy())
                continue
            _compare_dicts_recurse(source[i], target[i], new_path, diff_paths, removed_paths)
    elif isinstance(target, dict) and isinstance(source, dict):
        s_keys = source.keys()
        t_keys = target.keys()
        keys = set(s_keys).union(t_keys)
        for k in keys:
            new_path = path + [k]
            if k not in s_keys:
                diff_paths.append(new_path.copy())
                continue
            if k not in t_keys:
                removed_paths.append(new_path.copy())
                continue
            _compare_dicts_recurse(source[k], target[k], new_path, diff_paths, removed_paths)
    elif source != target:
        diff_paths.append(path.copy())
