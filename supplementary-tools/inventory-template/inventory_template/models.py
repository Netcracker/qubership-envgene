import os
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

ENVGENE_NULL_VALUE = "envgeneNullValue"
ENV_DEFINITION_BLOCK = "envDefinition"
ENV_DEFINITION_OBJECT_NAME = "env_definition"
INVENTORY_DIR = "Inventory"
TEMPLATE_API_VERSION = "v1"
TEMPLATE_KIND = "InventoryTemplate"

ParamPath = tuple[str, ...]


class CliError(Exception):
    pass


class ExportRule(StrEnum):
    KEEP = "keep"
    REQUIRE = "require"
    EXCLUDE = "exclude"


class Command(StrEnum):
    GENERATE_INVENTORY_TEMPLATE = "generate-inventory-template"
    GENERATE_ENV = "generate-env"
    INIT_SCHEMAS = "init-schemas"
    INIT_VALUES = "init-values"


class Action(StrEnum):
    CREATE = "create"
    MERGE = "merge"


class Place(StrEnum):
    ENV = "env"
    CLUSTER = "cluster"
    SITE = "site"


LEVELS = (Place.ENV, Place.CLUSTER, Place.SITE)


def level_dir(env_dir: Path, place: Place) -> Path:
    if place is Place.ENV:
        return env_dir / INVENTORY_DIR
    if place is Place.CLUSTER:
        return env_dir.parent
    return env_dir.parent.parent


@dataclass(frozen=True)
class InventoryObjectType:
    block: str
    target_dir: str
    target_in_inventory_dir: bool
    lookup_dirs: tuple[str, ...]
    reference_paths: tuple[ParamPath, ...]
    lookup_in_inventory_dir: bool = False
    is_credentials: bool = False
    unread_dirs: tuple[str, ...] = ()
    schema_dir: str = ""

    def target_path(self, env_dir: Path, place: Place, name: str) -> Path:
        base = level_dir(env_dir, place) if self.target_in_inventory_dir or place is not Place.ENV else env_dir
        return base / self.target_dir / f"{name}.yml"


PARAM_SETS = InventoryObjectType(
    block="paramSets",
    target_dir="parameters",
    target_in_inventory_dir=True,
    lookup_dirs=("parameters",),
    reference_paths=(("envTemplate", "envSpecificParamsets"),
                     ("envTemplate", "envSpecificE2EParamsets"),
                     ("envTemplate", "envSpecificTechnicalParamsets")),
)
CREDENTIALS = InventoryObjectType(
    block="credentials",
    target_dir="credentials",
    target_in_inventory_dir=True,
    lookup_dirs=("credentials", "Credentials", "shared-credentials"),
    reference_paths=(("envTemplate", "sharedMasterCredentialFiles"),),
    is_credentials=True,
)
RESOURCE_PROFILES = InventoryObjectType(
    block="resourceProfiles",
    target_dir="resource_profiles",
    target_in_inventory_dir=True,
    lookup_dirs=("resource_profiles", "rp_override", "Profiles", "parameters"),
    reference_paths=(("envTemplate", "envSpecificResourceProfiles"),),
)
SHARED_TEMPLATE_VARIABLES = InventoryObjectType(
    block="sharedTemplateVariables",
    target_dir="configuration",
    target_in_inventory_dir=True,
    lookup_dirs=("configuration", "configurations"),
    reference_paths=(("envTemplate", "sharedTemplateVariables"),),
    lookup_in_inventory_dir=True,
    unread_dirs=("shared_template_variables",),
    schema_dir="shared_template_variables",
)

OBJECT_TYPES: tuple[InventoryObjectType, ...] = (PARAM_SETS, CREDENTIALS, RESOURCE_PROFILES, SHARED_TEMPLATE_VARIABLES)
OBJECT_TYPES_BY_BLOCK = {obj_type.block: obj_type for obj_type in OBJECT_TYPES}


@dataclass(frozen=True)
class ObjectRef:
    obj_type: InventoryObjectType
    name: str

    def __str__(self) -> str:
        return f"{self.obj_type.block}/{self.name}"


class Mark(StrEnum):
    CREATED = "created"
    MERGED = "merged"
    UNCHANGED = "unchanged"
    SKIPPED = "skipped"
    EXPORTED = "exported"


@dataclass
class ReportLine:
    mark: Mark
    subject: str
    info: str = ""
    details: list[tuple[str, list[str]]] = field(default_factory=list)
    verbose_details: list[tuple[str, list[str]]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class Diagnostics:
    lines: list[ReportLine] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    to_fill: int = 0
    from_values: int = 0

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warning(self, message: str) -> None:
        self.warnings.append(message)

    def add(self, line: ReportLine) -> ReportLine:
        self.lines.append(line)
        return line

    @property
    def warning_count(self) -> int:
        return len(self.warnings) + sum(len(line.warnings) for line in self.lines)

    def raise_if_errors(self) -> None:
        if self.errors:
            raise CommandFailed(self)


class CommandFailed(CliError):

    def __init__(self, diagnostics: "Diagnostics"):
        super().__init__("\n".join(diagnostics.errors))
        self.diagnostics = diagnostics


def format_path(path: ParamPath) -> str:
    result = ""
    for step in path:
        result += step if isinstance(step, ItemStep) or not result else f".{step}"
    return result


ITEM_IDENTITY_KEYS = ("appName", "name")


class ItemStep(str):

    def __new__(cls, identity: str) -> "ItemStep":
        step = super().__new__(cls, f"[{identity}]")
        step.identity = identity
        return step

    def __getnewargs__(self) -> tuple[str]:
        return (self.identity,)


def identity_key(item: object) -> str | None:
    if isinstance(item, dict):
        for key in ITEM_IDENTITY_KEYS:
            if isinstance(item.get(key), str) and item[key]:
                return key
    return None


def is_keyed_list(value: object) -> bool:
    if not isinstance(value, list) or not value:
        return False
    keys = [identity_key(item) for item in value]
    if None in keys:
        return False
    identities = [item[key] for item, key in zip(value, keys)]
    return len(set(identities)) == len(identities)


def find_item(items: object, identity: str) -> dict | None:
    if not isinstance(items, list):
        return None
    for item in items:
        key = identity_key(item)
        if key and item[key] == identity:
            return item
    return None


def child_at(container: object, step: str) -> object:
    if isinstance(step, ItemStep):
        return find_item(container, step.identity)
    return container.get(step) if isinstance(container, dict) else None


ENVIRONMENTS_DIR = "environments"


def env_dir_of(repo: Path, cluster: str, env: str) -> Path:
    return repo / ENVIRONMENTS_DIR / cluster / env


@dataclass(frozen=True)
class EnvLocation:
    repo: Path
    cluster: str
    env: str

    @property
    def env_dir(self) -> Path:
        return env_dir_of(self.repo, self.cluster, self.env)

    def __str__(self) -> str:
        return f"{self.cluster}/{self.env}"

    @classmethod
    def from_path(cls, path: Path) -> "EnvLocation":
        env_dir = Path(path).resolve()
        if env_dir.parent.parent.name != ENVIRONMENTS_DIR:
            raise CliError(f"--env {path}: expected the directory of an environment, "
                           f"<repo>{os.sep}{ENVIRONMENTS_DIR}{os.sep}<cluster>{os.sep}<env>")
        repo = env_dir.parent.parent.parent
        if not (repo / ENVIRONMENTS_DIR).is_dir():
            raise CliError(f"--env {path}: directory {repo / ENVIRONMENTS_DIR} does not exist")
        return cls(repo, env_dir.parent.name, env_dir.name)


def env_definition_path(env_dir: Path) -> Path:
    return env_dir / INVENTORY_DIR / "env_definition.yml"


def relative(path: Path, repo: Path) -> str:
    try:
        return Path(path).resolve().relative_to(Path(repo).resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()
