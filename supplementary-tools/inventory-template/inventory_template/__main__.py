import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from inventory_template.applier import apply_content
from inventory_template.exporter import export_template
from inventory_template.models import (CliError, Command, CommandFailed, Diagnostics, EnvLocation,
                                           env_definition_path)
from inventory_template.planner import plan
from inventory_template.report import Style, color_enabled, print_report, render
from inventory_template.rules import README_NAME, load_rules
from inventory_template.schema_drafts import init_schemas
from inventory_template.template_folder import TemplateFolder, values_file_of
from inventory_template.template_rules import TemplateRules, read_template
from inventory_template.values import apply_values, init_values, load_values
from inventory_template.yaml_io import dump, write_text

FILL_HINT = "replace envgeneNullValue with the values of the environment, or set them in values/<env>.yml"


@dataclass
class Run:
    """What a command works on: the template folder in the template repository, or a template file
    (generate-env from an artifact)."""
    folder: TemplateFolder | None = None
    template_file: Path | None = None
    env: EnvLocation | None = None
    target_env: str | None = None

    @property
    def template(self) -> Path:
        return self.template_file if self.template_file else self.folder.template

    def location(self) -> str:
        return f"template: {self.template_file}" if self.template_file else f"template folder: {self.folder.path}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="inventory_template", description="Inventory Template CLI")
    commands = parser.add_subparsers(dest="command", required=True)

    folder = argparse.ArgumentParser(add_help=False)
    folder.add_argument("--template-repo", type=Path, required=True,
                        help="Root of the template repository; the template folder is "
                             "<template-repo>/templates/inventory_templates/<name>")
    folder.add_argument("--name", required=True,
                        help="Name of the Inventory Template: lowercase letters, digits and hyphens, "
                             "for example bss-business")
    reference = argparse.ArgumentParser(add_help=False)
    reference.add_argument("--env", type=Path, required=True,
                           help="Directory of the reference environment: <instance-repo>/environments/<cluster>/<env>")

    commands.add_parser(Command.INIT_SCHEMAS.value, parents=[reference, folder],
                        help="Write draft export schemas of the reference environment to <template folder>/schemas")
    commands.add_parser(Command.GENERATE_INVENTORY_TEMPLATE.value, parents=[reference, folder],
                        help="Write the Inventory Template of the reference environment to "
                             "<template folder>/<name>.yml")
    init_values_parser = commands.add_parser(Command.INIT_VALUES.value, parents=[folder],
                                             help="Write the Inventory values draft of a target environment to "
                                                  "<template folder>/values/<env>.yml")
    init_values_parser.add_argument("--target-env", required=True,
                                    help="Name of the target environment; it names the file values/<env>.yml")
    generate_env = commands.add_parser(Command.GENERATE_ENV.value,
                                       help="Create or update the target environment from the Inventory Template "
                                            "and values/<env>.yml next to it")
    generate_env.add_argument("--env", type=Path, required=True,
                              help="Directory of the target environment: <instance-repo>/environments/<cluster>/<env>")
    generate_env.add_argument("--template", type=Path,
                              help="Inventory Template file, for example from the artifact: "
                                   "templates/inventory_templates/<name>/<name>.yml")
    generate_env.add_argument("--template-repo", type=Path,
                              help="Root of the template repository, with --name, instead of --template")
    generate_env.add_argument("--name", help="Name of the Inventory Template, with --template-repo")
    return parser


def make_run(command: Command, args: argparse.Namespace) -> Run:
    if command is Command.GENERATE_ENV:
        env = EnvLocation.from_path(args.env)
        if args.template and (args.template_repo or args.name):
            raise CliError("pass either --template or --template-repo with --name, not both")
        if args.template:
            return Run(template_file=Path(args.template), env=env)
        if args.template_repo and args.name:
            return Run(folder=TemplateFolder(args.template_repo, args.name), env=env)
        raise CliError("pass --template <file>, or --template-repo with --name")
    folder = TemplateFolder(args.template_repo, args.name)
    if command is Command.INIT_VALUES:
        return Run(folder=folder, target_env=_env_name(args.target_env))
    return Run(folder=folder, env=EnvLocation.from_path(args.env))


def _env_name(name: str) -> str:
    if not name or "/" in name or "\\" in name or name in (".", ".."):
        raise CliError(f"--target-env '{name}': expected the name of the environment, without the cluster")
    return name


def run_init_schemas(run: Run) -> tuple[Diagnostics, list[str]]:
    diagnostics = init_schemas(run.env, run.folder.schemas)
    return diagnostics, [f"read {run.folder.schemas / README_NAME}",
                         f"set keep / exclude and fill _description in {run.folder.schemas} where needed",
                         "run generate-inventory-template"]


def run_generate_inventory_template(run: Run) -> tuple[Diagnostics, list[str]]:
    folder = run.folder
    schemas = folder.require_schemas()
    previous = read_template(folder.template)[0] if folder.template.is_file() else None
    template, diagnostics = export_template(run.env, load_rules(schemas), folder.name, previous, schemas)
    write_text(folder.template, dump(template))
    return diagnostics, [f"review {folder.template}",
                         "optionally, run init-values for a target environment whose values are known",
                         "commit the template folder to the template repository"]


def run_init_values(run: Run) -> tuple[Diagnostics, list[str]]:
    folder = run.folder
    template, text = read_template(folder.require_template())
    values_file = folder.values_file(run.target_env)
    diagnostics = init_values(template, text, values_file, folder.name, run.target_env)
    return diagnostics, [f"set the values in {values_file}", "commit the template folder"]


def run_generate_env(run: Run) -> tuple[Diagnostics, list[str]]:
    template_path = run.template
    if not template_path.is_file():
        raise CliError(f"no Inventory Template {template_path}")
    template, text = read_template(template_path)
    rules = TemplateRules(template, text)
    diagnostics = Diagnostics()
    infos = None
    values_file = values_file_of(template_path, run.env.env)
    if values_file.is_file():
        name = (template.get("metadata") or {}).get("name")
        template, infos = apply_values(template, load_values(values_file, name), rules, diagnostics)
    result = plan(template, run.env, rules, infos)
    result.diagnostics.warnings = diagnostics.warnings + result.diagnostics.warnings
    if not result.content:
        return result.diagnostics, ["nothing to do: the environment already matches the template"]
    apply_content(result.content, run.env.repo, run.env.env_dir, result.diagnostics, result.descriptions)
    steps = [FILL_HINT] if result.diagnostics.to_fill else []
    return result.diagnostics, [*steps, "review the changes with git diff", "commit"]


def _header(command: Command, run: Run | None, args: argparse.Namespace, env_existed: bool | None) -> str:
    if command is Command.INIT_VALUES:
        target = getattr(args, "target_env", "")
    else:
        target = str(run.env) if run and run.env else str(getattr(args, "env", ""))
    if command is Command.GENERATE_ENV and env_existed is not None:
        target += " (existing, update)" if env_existed else " (new)"
    parts = [str(command), target]
    if run:
        parts.append(run.location())
        if command is Command.GENERATE_ENV and run.env:
            values_file = values_file_of(run.template, run.env.env)
            if values_file.is_file():
                parts.append(f"values: {values_file}")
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
    run, env_existed = None, None
    try:
        run = make_run(command, args)
        if run.env:
            env_existed = env_definition_path(run.env.env_dir).is_file()
        diagnostics, next_steps = RUNNERS[command](run)
    except CliError as e:
        failed = e.diagnostics if isinstance(e, CommandFailed) else Diagnostics(errors=[str(e)])
        print_report(render(failed, _header(command, run, args, env_existed),
                            style=Style(color_enabled(sys.stderr))), failed=True)
        return 1
    print_report(render(diagnostics, _header(command, run, args, env_existed), next_steps,
                        Style(color_enabled(sys.stdout))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
