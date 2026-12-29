"""Comments of ruyaml documents: remove, normalize, align, copy."""
from ruyaml import CommentedMap, CommentedSeq


def remove_all_comments(data):
    if not isinstance(data, (CommentedMap, CommentedSeq)):
        return
    if data.ca:
        data.ca.comment = None
        if data.ca.items:
            data.ca.items.clear()
    children = data.values() if isinstance(data, CommentedMap) else data
    for child in children:
        remove_all_comments(child)


def remove_empty_list_comments(data):
    # There are cases when list has values and those values have comments related
    # to them. When all values are removed from list, comments are left behind
    # and when rendered by ruyaml create an invalid file content that makes
    # future parsing to fail. To avoid this we clean up those comments
    if isinstance(data, CommentedMap):
        for key, value in data.items():
            if isinstance(value, list) and not value:
                if data.ca and data.ca.items and key in data.ca.items:
                    comment_info = data.ca.items[key]
                    if len(comment_info) > 3:
                        comment_info[3] = None
            if isinstance(value, (CommentedMap, CommentedSeq)):
                remove_empty_list_comments(value)
    elif isinstance(data, CommentedSeq):
        for item in data:
            if isinstance(item, (CommentedMap, CommentedSeq)):
                remove_empty_list_comments(item)



def normalize_comments(data):
    if isinstance(data, (CommentedMap, CommentedSeq)):
        for key in [k for k, v in data.ca.items.items() if v is None]:
            del data.ca.items[key]
        eol_index = 2 if isinstance(data, CommentedMap) else 0
        tokens = [t[eol_index] if len(t) > eol_index else None for t in data.ca.items.values()]
        if data.ca.comment:
            tokens.append(data.ca.comment[0])
        for token in tokens:
            if token is not None and not isinstance(token, list) and token.value.lstrip(" ").startswith("#"):
                token.value = token.value.lstrip(" ")
                token.column = 0
    if isinstance(data, dict):
        for child in data.values():
            normalize_comments(child)
    elif isinstance(data, list):
        for child in data:
            normalize_comments(child)


def deleteCommentByKey(yamlContent, key):
    if yamlContent.ca:
        yamlContent.ca.items.pop(key, None)


def alignYamlComments(yamlContent, extra_indent=0):
    is_dict = isinstance(yamlContent, dict)
    if not is_dict and not isinstance(yamlContent, list):
        return None

    comments = yamlContent.ca.items.values()
    if comments:
        max_col = max(map(lambda x: x[2].column if x[2] else 0, comments), default=0)
        for comment in comments:
            if (comment[2]):
                comment[2].column = max_col + extra_indent
    for element in (yamlContent.values() if is_dict else yamlContent):
        alignYamlComments(element, extra_indent=extra_indent)
    return None


def copy_comment_by_key(target_yaml, source_yaml, key):
    comment = source_yaml.ca.items.get(key)
    if comment is None:
        target_yaml.ca.items.pop(key, None)
    else:
        target_yaml.ca.items[key] = comment
