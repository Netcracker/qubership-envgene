from os import path, makedirs
from pathlib import Path

from effective_set.dd_downloading import download_dd_and_chart_artifacts, resolve_dd_artifacts
from envgene.common.env import getenv_with_error
from envgene.yaml.io import openYaml
from envgene.core.paths import get_sboms_dir
from envgene.common.logging import logger
from envgene.files.ops import delete_dir_if_exists
from envgene.instance.config import get_artifact_coordinate_source, get_sbom_cache_enabled
from envgene.instance.deploy_plan import EnvgeneDeployPlan
from envgene.files.json import writeJsonToFile
from sbom_generator.generate_bom import Generator, SBOMOutput, exclude_resolved_apps
from pipeline.pipeline_parameters import PipelineParametersHandler
from envgene.yaml.io import write_yaml_file



def generate_sboms(ctx: PipelineParametersHandler) -> None:
    deploy_plan = ctx.resolve_source_dp()
    work_dir = getenv_with_error('CI_PROJECT_DIR')
    app_sboms_path = get_sboms_dir(work_dir)

    if not get_sbom_cache_enabled():
        delete_dir_if_exists(app_sboms_path)

    if deploy_plan is None or not deploy_plan.entities:
        logger.info('No deploy plan found, skipping SBOM generation')
        return

    snapshot_apps = [app for app in deploy_plan.entities if app.version.endswith('-SNAPSHOT')]
    if snapshot_apps:
        resolved_dd_artifacts = resolve_dd_artifacts([app.version for app in snapshot_apps], ctx=ctx)
        resolved_versions = {}
        for app, artifact in zip(snapshot_apps, resolved_dd_artifacts):
            if not artifact.source.resolved_version:
                logger.warning(f'Snapshot version of {app.version} was not resolved, keeping it as requested')
                continue
            app_name = app.version.split(':', 1)[0]
            resolved_versions[app.version] = f'{app_name}:{artifact.source.resolved_version}'

        for plan in (ctx.deploy_plan, ctx.deploy_plan_delta):
            for app in plan.entities:
                if app.version in resolved_versions:
                    app.version = resolved_versions[app.version]

        ctx.deploy_plan.write()
        if ctx.deploy_plan_delta.entities:
            ctx.deploy_plan_delta.write(EnvgeneDeployPlan.delta_path())

    apps_needing_sbom = exclude_resolved_apps(deploy_plan, app_sboms_path)
    artifact_coordinate_source = get_artifact_coordinate_source()
    logger.info(f"artifact_coordinate_source: {artifact_coordinate_source.value.lower()}")
    unresolved_app_versions = [app.version for app in apps_needing_sbom]
    if ctx.is_gitlab_deploy():
        dd_artifacts = download_dd_and_chart_artifacts(
            [app.version for app in deploy_plan.entities], ctx.helm_map_repositories, artifact_coordinate_source,
            ctx=ctx, unresolved_app_versions=unresolved_app_versions)
    elif apps_needing_sbom:
        dd_artifacts = download_dd_and_chart_artifacts(
            unresolved_app_versions, ctx.helm_map_repositories, artifact_coordinate_source, ctx=ctx)

    if not apps_needing_sbom:
        logger.info('All applications already have SBOMs, skipping SBOM generation')
        return

    sbom_and_regs: SBOMOutput = Generator.generate_bom_by_content(
        sd_content=EnvgeneDeployPlan(entities=apps_needing_sbom),
        dd_artifacts=dd_artifacts,
        sbom_dir_path=app_sboms_path,
        artifact_coordinate_source=artifact_coordinate_source)

    for id, sbom in sbom_and_regs.sboms.items():
        app_name = id.split(":")[0]
        app_sbom_path = Path(f"{app_sboms_path}/{app_name}")
        app_sbom_path.mkdir(parents=True, exist_ok=True)
        writeJsonToFile(f'{app_sbom_path}/{id.replace(":", "-")}.sbom.json', sbom)

    curr_registries_path = f'{work_dir}/configuration/registry.yml'
    curr_registries = openYaml(curr_registries_path, allow_default=True)
    for id, reg in sbom_and_regs.registries.items():
        curr_registries[id] = reg.model_dump(mode='json')
    makedirs(path.dirname(curr_registries_path), exist_ok=True)
    write_yaml_file(curr_registries_path, curr_registries)
