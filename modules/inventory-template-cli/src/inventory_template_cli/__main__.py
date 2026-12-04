import argparse
import sys
from pathlib import Path

from inventory_template_cli.applier import apply_content
from inventory_template_cli.exporter import export_template
from inventory_template_cli.models import (CliError, Command, CommandFailed, Diagnostics, EnvLocation,
                                           env_definition_path)
from inventory_template_cli.planner import plan
from inventory_template_cli.report import Style, color_enabled, print_report, render
from inventory_template_cli.rules import README_NAME, load_rules
from inventory_template_cli.schema_drafts import init_schemas
from inventory_template_cli.values import apply_values, init_values, load_values, values_dir_of
from inventory_template_cli.yaml_io import dump, read_plain, write_text

SCHEMAS_DIR = "schemas"
TEMPLATE_DIR = "template"
TEMPLATE_FILE = "inventory-template.yml"
FILL_HINT = "replace envgeneNullValue with the values of the environment, or set them in Inventory values"


class Workspace:

    def __init__(self, path: Path):
        self.path = Path(path)
        if self.path.is_file():
            raise CliError(f"--workspace {path} is a file; pass a directory")

    @property
    def schemas(self) -> Path:
        return self.path / SCHEMAS_DIR

    @property
    def template(self) -> Path:
        return self.path / TEMPLATE_DIR / TEMPLATE_FILE

    def values(self, env: EnvLocation) -> Path:
        return values_dir_of(self.path, env)

    def require_schemas(self) -> Path:
        if not self.schemas.is_dir():
            raise CliError(f"no export schemas in {self.schemas}; run init-schemas with this workspace first")
        return self.schemas


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="inventory_template_cli", description="Inventory Template CLI")
    commands = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--env", type=Path, required=True,
                        help="Directory of the environment: <repo>/environments/<cluster>/<env>")
    common.add_argument("--workspace", type=Path, required=True,
                        help="Working directory of the reference environment: schemas, template, values")
    commands.add_parser(Command.INIT_SCHEMAS.value, parents=[common],
                        help="Write draft export schemas of the reference environment to <workspace>/schemas")
    commands.add_parser(Command.GENERATE_INVENTORY_TEMPLATE.value, parents=[common],
                        help=f"Write the Inventory template of the reference environment to <workspace>/{TEMPLATE_DIR}/{TEMPLATE_FILE}")
    commands.add_parser(Command.INIT_VALUES.value, parents=[common],
                        help="Write the Inventory values draft of the target environment to "
                             "<workspace>/values/<cluster>/<env>")
    commands.add_parser(Command.GENERATE_ENV.value, parents=[common],
                        help="Create or update the target environment from the Inventory template and its values")
    return parser


def run_init_schemas(ws: Workspace, env: EnvLocation) -> tuple[Diagnostics, list[str]]:
    diagnostics = init_schemas(env, ws.schemas)
    return diagnostics, [f"read {ws.schemas / README_NAME}",
                         f"set keep / exclude and fill _description in {ws.schemas} where needed",
                         "run generate-inventory-template"]


def run_generate_inventory_template(ws: Workspace, env: EnvLocation) -> tuple[Diagnostics, list[str]]:
    template, diagnostics = export_template(env, load_rules(ws.require_schemas()))
    write_text(ws.template, dump(template))
    return diagnostics, [f"review {ws.template}", "run init-values for each target environment"]


def run_init_values(ws: Workspace, env: EnvLocation) -> tuple[Diagnostics, list[str]]:
    values_dir = ws.values(env)
    diagnostics = init_values(ws.require_schemas(), values_dir)
    return diagnostics, [f"set the values in {values_dir}", "run generate-env"]


def run_generate_env(ws: Workspace, env: EnvLocation) -> tuple[Diagnostics, list[str]]:
    if not ws.template.is_file():
        raise CliError(f"no Inventory template {ws.template}; run generate-inventory-template with this workspace")
    try:
        template = read_plain(ws.template)
    except ValueError as e:
        raise CliError(str(e)) from e
    rules = load_rules(ws.require_schemas())
    diagnostics = Diagnostics()
    infos = None
    values_dir = ws.values(env)
    if values_dir.is_dir():
        template, infos = apply_values(template, load_values(values_dir), rules, diagnostics)
    result = plan(template, env, rules, infos)
    result.diagnostics.warnings = diagnostics.warnings + result.diagnostics.warnings
    if not result.content:
        return result.diagnostics, ["nothing to do: the environment already matches the template"]
    apply_content(result.content, env.repo, env.env_dir, result.diagnostics, result.descriptions)
    steps = [FILL_HINT] if result.diagnostics.to_fill else []
    return result.diagnostics, [*steps, "review the changes with git diff", "commit"]


def _header(command: Command, ws: Workspace, env: EnvLocation | None, raw_env: Path,
            env_existed: bool | None) -> str:
    target = str(env) if env else str(raw_env)
    if command is Command.GENERATE_ENV and env_existed is not None:
        target += " (existing, update)" if env_existed else " (new)"
    parts = [str(command), target, f"workspace: {ws.path}"]
    if command is Command.GENERATE_ENV and env and ws.values(env).is_dir():
        parts.append(f"values: {ws.values(env)}")
    return " | ".join(parts)


RUNNERS = {Command.INIT_SCHEMAS: run_init_schemas,
           Command.GENERATE_INVENTORY_TEMPLATE: run_generate_inventory_template,
           Command.INIT_VALUES: run_init_values,
           Command.GENERATE_ENV: run_generate_env}


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    command = Command(args.command)
    env, env_existed = None, None
    ws = None
    try:
        ws = Workspace(args.workspace)
        env = EnvLocation.from_path(args.env)
        env_existed = env_definition_path(env.env_dir).is_file()
        diagnostics, next_steps = RUNNERS[command](ws, env)
    except CliError as e:
        failed = e.diagnostics if isinstance(e, CommandFailed) else Diagnostics(errors=[str(e)])
        header = _header(command, ws, env, args.env, env_existed) if ws else f"{command} | {args.env}"
        print_report(render(failed, header, style=Style(color_enabled(sys.stderr))), failed=True)
        return 1
    header = _header(command, ws, env, args.env, env_existed)
    print_report(render(diagnostics, header, next_steps, Style(color_enabled(sys.stdout))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
