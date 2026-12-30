import re
from pathlib import Path

from inventory_template.models import CliError

INVENTORY_TEMPLATES_DIR = Path("templates") / "inventory_templates"
SCHEMAS_DIR = "schemas"
VALUES_DIR = "values"
TEMPLATE_SUFFIX = ".yml"
NAME_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_RULE = "lowercase Latin letters, digits and single hyphens, for example bss-business"


def validate_name(name: str) -> str:
    if not NAME_PATTERN.fullmatch(name or ""):
        raise CliError(f"--name '{name}': the Inventory Template name must contain {NAME_RULE}")
    return name


def values_file_of(template_file: Path, env_name: str) -> Path:
    """Inventory values of a target environment: values/<env>.yml next to the template file."""
    return Path(template_file).parent / VALUES_DIR / f"{env_name}{TEMPLATE_SUFFIX}"


class TemplateFolder:
    """Folder of one Inventory Template in the template repository:
    <template-repo>/templates/inventory_templates/<name>/ with <name>.yml, values/ and schemas/."""

    def __init__(self, template_repo: Path, name: str):
        self.template_repo = Path(template_repo)
        if not self.template_repo.is_dir():
            raise CliError(f"--template-repo {template_repo}: directory does not exist")
        self.name = validate_name(name)
        self.path = self.template_repo / INVENTORY_TEMPLATES_DIR / self.name

    @property
    def schemas(self) -> Path:
        return self.path / SCHEMAS_DIR

    @property
    def template(self) -> Path:
        return self.path / f"{self.name}{TEMPLATE_SUFFIX}"

    def values_file(self, env_name: str) -> Path:
        return values_file_of(self.template, env_name)

    def require_schemas(self) -> Path:
        if not self.schemas.is_dir():
            raise CliError(f"no export schemas in {self.schemas}; run init-schemas with this --name first")
        return self.schemas

    def require_template(self) -> Path:
        if not self.template.is_file():
            raise CliError(f"no Inventory Template {self.template}; run generate-inventory-template with this "
                           f"--name first")
        return self.template
