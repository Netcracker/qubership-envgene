"""YAML-backed pydantic models: YamlBacked, YamlModel, SchemaValidatedModel, checked containers."""
from typing import Annotated, Any, ClassVar, Optional, Union, get_args, get_origin

from pydantic import (
    BaseModel, ConfigDict, PlainValidator, PrivateAttr, TypeAdapter, ValidationInfo,
    model_validator,
)
from ruyaml import CommentedMap, CommentedSeq

from envgene.yaml.schema import validate_yaml_by_scheme_or_fail


def _require_mapping(value: Any) -> Any:
    if not isinstance(value, dict):
        raise ValueError(f"Input should be a mapping, got {type(value).__name__}")
    return value


YamlMapping = Annotated[dict[str, Any], PlainValidator(_require_mapping)]


def _unwrap(annotation):
    if get_origin(annotation) is Annotated:
        return _unwrap(get_args(annotation)[0])
    return annotation


def _pair_types(annotation):
    origin = get_origin(_unwrap(annotation))
    args = get_args(_unwrap(annotation))
    if origin is dict and len(args) == 2:
        return args
    if origin is list and len(args) == 1:
        return (int, args[0])
    return (Any, Any)


def _coerce(annotation, value):
    if annotation in (Any, object):
        return value
    origin = get_origin(annotation)
    if origin is None and isinstance(value, annotation):
        return value
    strict = annotation in (str, int, float, bool)
    coerced = TypeAdapter(annotation).validate_python(value, strict=strict)
    if isinstance(value, dict) and isinstance(coerced, dict) and coerced == value:
        coerced = value
    return _guard_container(coerced, annotation)


class CheckedMap(CommentedMap):
    def __init__(self, data=None, annotation=None):
        CommentedMap.__init__(self)
        self._annotation = annotation or dict[str, Any]
        self._quiet = True
        if isinstance(data, dict):
            for key, value in data.items():
                self[key] = value
            if hasattr(data, "copy_attributes"):
                data.copy_attributes(self)
        self._quiet = False

    def _stored(self, key, value):
        key_type, value_type = _pair_types(self._annotation)
        if self._quiet:
            return _guard_container(value, value_type)
        _coerce(key_type, key)
        return _coerce(value_type, value)

    def __setitem__(self, key, value):
        CommentedMap.__setitem__(self, key, self._stored(key, value))

    def insert(self, pos, key, value, comment=None):
        CommentedMap.insert(self, pos, key, self._stored(key, value), comment)

    def update(self, *args, **kwargs):
        incoming = {}
        for arg in args:
            incoming.update(arg)
        incoming.update(kwargs)
        for key, value in incoming.items():
            self[key] = value

    def setdefault(self, key, default=None):
        if key not in self:
            self[key] = default
        return self[key]


class CheckedList(list):
    def __init__(self, items=(), annotation=None):
        list.__init__(self)
        self._annotation = annotation or list[Any]
        for item in items:
            self.append(item)

    def _stored(self, item):
        return _coerce(_pair_types(self._annotation)[1], item)

    def append(self, item):
        list.append(self, self._stored(item))

    def insert(self, index, item):
        list.insert(self, index, self._stored(item))

    def extend(self, items):
        list.extend(self, [self._stored(item) for item in items])

    def __setitem__(self, index, value):
        if isinstance(index, slice):
            list.__setitem__(self, index, [self._stored(item) for item in value])
            return
        list.__setitem__(self, index, self._stored(value))

    def __iadd__(self, items):
        self.extend(items)
        return self


def _container_annotation(annotation):
    annotation = _unwrap(annotation)
    if get_origin(annotation) is Union:
        args = [arg for arg in get_args(annotation) if arg is not type(None)]
        if len(args) == 1:
            return _container_annotation(args[0])
    return annotation


def _guard_container(value, annotation):
    annotation = _container_annotation(annotation)
    origin = get_origin(annotation)
    if origin is list and isinstance(value, list) and not isinstance(value, CheckedList):
        return CheckedList(value, annotation)
    if origin is dict and isinstance(value, dict) and not isinstance(value, CheckedMap):
        return CheckedMap(value, annotation)
    return value


def bind_yaml(value: Any, node: Any) -> None:
    if isinstance(value, YamlBacked) and isinstance(node, dict):
        value._yaml = node if isinstance(node, CommentedMap) else CommentedMap(node)
        for key in value.keys():
            bind_yaml(value._child(key), value._yaml.get(key))
    elif isinstance(value, list) and isinstance(node, list):
        for item, item_node in zip(value, node):
            bind_yaml(item, item_node)


def _to_yaml_value(value: Any, current: Any) -> Any:
    if isinstance(value, YamlBacked):
        return value.to_yaml()
    if isinstance(value, CheckedMap):
        copied = CommentedMap()
        for key, item in value.items():
            copied[key] = _to_yaml_value(item, None)
        value.copy_attributes(copied)
        return copied
    if isinstance(value, list) and any(isinstance(item, YamlBacked) for item in value):
        seq = current if isinstance(current, CommentedSeq) else CommentedSeq()
        items = [_to_yaml_value(item, None) for item in value]
        seq.clear()
        seq.extend(items)
        return seq
    if isinstance(current, type(value)) and current == value:
        return current
    return value


class YamlBacked:
    @property
    def ca(self):
        return self._node().ca

    def _node(self) -> CommentedMap:
        if self._yaml is None:
            self._yaml = CommentedMap()
        return self._yaml

    def __getitem__(self, key):
        if key not in self.keys():
            raise KeyError(key)
        return self._child(key)

    def __setitem__(self, key, value):
        self.store_value(key, value)

    def __contains__(self, key) -> bool:
        return key in self.keys()

    def __iter__(self):
        return iter(self.keys())

    def __len__(self) -> int:
        return len(self.keys())

    def get(self, key, default=None):
        return self[key] if key in self else default

    def items(self) -> list:
        return [(key, self._child(key)) for key in self.keys()]

    def values(self) -> list:
        return [self._child(key) for key in self.keys()]

    def _store_node_value(self, key, value, comment) -> None:
        node = self._node()
        node.pop(key, None)
        node[key] = value
        bind_yaml(self._child(key), value)
        node.ca.items.pop(key, None)
        if comment:
            node.yaml_add_eol_comment(comment, key=key)

    def to_yaml(self) -> CommentedMap:
        node = self._node()
        for key in self.keys():
            node[key] = _to_yaml_value(self._child(key), node.get(key))
        return node


class YamlModel(YamlBacked, BaseModel):
    model_config = ConfigDict(validate_assignment=True, arbitrary_types_allowed=True)
    _yaml: Optional[CommentedMap] = PrivateAttr(default=None)

    def _child(self, key):
        if key in type(self).model_fields:
            return getattr(self, key)
        return self.__pydantic_extra__[key]

    def keys(self) -> list:
        present = set(self.model_fields_set) | set(self.__pydantic_extra__ or {})
        ordered = [key for key in self._node() if key in present]
        return ordered + sorted(present - set(ordered))

    def store_value(self, key, value, comment="") -> None:
        setattr(self, key, value)
        self._store_node_value(key, self._child(key), comment)

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        field = self.__class__.model_fields.get(name)
        if field is None:
            return
        guarded = _guard_container(getattr(self, name), field.annotation)
        if guarded is not getattr(self, name):
            object.__setattr__(self, name, guarded)

    def model_post_init(self, context):
        for name, field in self.__class__.model_fields.items():
            guarded = _guard_container(getattr(self, name), field.annotation)
            if guarded is not getattr(self, name):
                object.__setattr__(self, name, guarded)


class SchemaValidatedModel(YamlModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)
    SCHEMA_NAME: ClassVar[str]

    @model_validator(mode="before")
    @classmethod
    def _validate_by_json_schema(cls, data: Any, info: ValidationInfo) -> Any:
        if isinstance(data, dict) and info.field_name is None:
            validate_yaml_by_scheme_or_fail(input_yaml_content=data, schema_name=cls.SCHEMA_NAME)
        return data
