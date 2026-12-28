from __future__ import annotations

from pathlib import Path

import click

from .discovery import DiscoveryError
from .engine import run_check
from .helm_catalog import CATALOG_REPORT_DIRNAME, publish_catalog, release_temporary_catalog
from .html_report import ensure_report_ignored, render_html, report_path
from .report import JSON_REPORT_FILENAME, render, render_json
from .rule_config import RuleConfigError
from .rulemeta import RULES


@click.group()
def main() -> None:
    pass


@main.command("check")
@click.argument(
    "repo",
    required=False,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
)
@click.option(
    "-i",
    "--instance-repo",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Instance repository to check. Use instead of REPO.",
)
@click.option(
    "--console",
    is_flag=True,
    help="Also print findings in the console.",
)
@click.option(
    "-t",
    "--template-repo",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help=(
        "Optional template repository for PLACE-12 and for TPL-11 template literals "
        "(repository root or templates directory). TPL-11 instance macros run without it."
    ),
)
@click.option(
    "--helm-parameter-catalog",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Directory of ready <application>.yaml Helm parameter catalogs for PLACE-13.",
)
@click.option(
    "-r",
    "--rule",
    "rules",
    multiple=True,
    metavar="RULE",
    help="Run only RULE. Repeat the option or separate IDs with commas. A named rule runs even when disabled.",
)
def check_cmd(
    repo: Path | None,
    instance_repo: Path | None,
    console: bool,
    template_repo: Path | None,
    helm_parameter_catalog: Path | None,
    rules: tuple[str, ...],
) -> None:
    """Check REPO or --instance-repo (the current directory by default) and save HTML and JSON reports.

    TPL-11 instance macros run without --template-repo. Pass -i, or run the command from the instance repository.
    """
    if repo is not None and instance_repo is not None:
        raise click.UsageError("Use either REPO or --instance-repo/-i, not both.")
    repo = (instance_repo or repo or Path(".")).resolve()
    try:
        result = run_check(
            repo,
            template_repo=template_repo,
            helm_parameter_catalog=helm_parameter_catalog,
            rules=_selected_rules(rules),
        )
    except (DiscoveryError, RuleConfigError) as exc:
        click.echo(str(exc), err=True)
        raise SystemExit(2) from exc
    if console:
        click.echo(
            render(
                result.findings,
                disabled_rules=result.disabled_rules,
                not_applicable_rules=result.not_applicable_rules,
                execution_errors=result.execution_errors,
            ),
            nl=False,
        )
    for error in result.execution_errors:
        click.echo(f"{error.rule} did not finish: {error.message}", err=True)
    for note in result.skipped:
        click.echo(note, err=True)
    reports = (
        (
            "HTML",
            report_path(repo),
            render_html,
            {"skipped": result.skipped, "execution_errors": result.execution_errors},
        ),
        (
            "JSON",
            repo / JSON_REPORT_FILENAME,
            render_json,
            {"skipped_checks": result.skipped_checks, "execution_errors": result.execution_errors},
        ),
    )
    for label, path, renderer, extra in reports:
        try:
            path.write_text(
                renderer(
                    result.findings,
                    repo,
                    disabled_rules=result.disabled_rules,
                    not_applicable_rules=result.not_applicable_rules,
                    **extra,
                ),
                encoding="utf-8",
            )
        except OSError as exc:
            click.echo(f"cannot write {label} report {path}: {exc}", err=True)
            raise SystemExit(2) from exc
    try:
        catalog_path = publish_catalog(result.helm_parameter_catalog, repo)
    except OSError as exc:
        release_temporary_catalog(
            result.helm_parameter_catalog if result.discard_helm_parameter_catalog else None
        )
        click.echo(f"cannot write Helm parameter catalog {repo / CATALOG_REPORT_DIRNAME}: {exc}", err=True)
        raise SystemExit(2) from exc
    if result.discard_helm_parameter_catalog:
        release_temporary_catalog(result.helm_parameter_catalog)
    ignored = [JSON_REPORT_FILENAME]
    if catalog_path is not None:
        ignored.append(CATALOG_REPORT_DIRNAME)
    try:
        ensure_report_ignored(repo, *ignored)
    except (OSError, UnicodeDecodeError) as exc:
        click.echo(f"cannot update .gitignore {repo / '.gitignore'}: {exc}", err=True)
    for label, path, _, _ in reports:
        click.echo(f"{label} report saved here: {path}", err=True)
    if catalog_path is not None:
        click.echo(f"Helm parameter catalog saved here: {catalog_path}", err=True)


def _selected_rules(values: tuple[str, ...]) -> tuple[str, ...] | None:
    if not values:
        return None
    selected: list[str] = []
    seen: set[str] = set()
    for value in values:
        for part in value.split(","):
            rule = part.strip()
            if not rule:
                raise click.UsageError("Rule ID is empty. Pass -r PLACE-1 or -r PLACE-1,PLACE-2.")
            if rule not in RULES:
                raise click.UsageError(f"Unknown rule {rule}.")
            if rule not in seen:
                seen.add(rule)
                selected.append(rule)
    return tuple(selected)
