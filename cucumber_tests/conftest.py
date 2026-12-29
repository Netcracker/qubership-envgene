import io
import sys
import pytest
import os
import subprocess
import tarfile
import time
import zipfile
import urllib.request
from pathlib import Path
from cucumber_tests.framework.workspace import EnvGeneWorkspace
from cucumber_tests.shared_steps.common_steps import *

# Fixture data for the mock_nexus server: one JSON manifest per artifact, plus the Jinja
# templates that get zipped up for the env-template artifacts. Kept as real files under
# test_data/mock_nexus/ (instead of inline strings) so their content is readable and diffable.
_MOCK_NEXUS_FIXTURES = Path(__file__).parent / "test_data" / "mock_nexus"


# The two manifest shapes every mock_nexus artifact needs: a plain Maven env-template artifact
# (configurations/maven_repository/artifacts[].id) or an application deployment descriptor
# (applications/deployGraph). Every manifest in this suite is one of these two shapes with only
# the coordinate/name/version/deployPostfix differing, so each is kept as a single template file
# with placeholders instead of one near-identical file per artifact.
_MAVEN_ARTIFACT_MANIFEST_PATH = _MOCK_NEXUS_FIXTURES / "manifests" / "maven-artifact.json"
_APP_DEPLOYMENT_DESCRIPTOR_PATH = _MOCK_NEXUS_FIXTURES / "manifests" / "app-deployment-descriptor.json"


def _write_maven_manifest(dest_dir: Path, filename: str, artifact_id: str, version: str) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    content = _MAVEN_ARTIFACT_MANIFEST_PATH.read_text(encoding="utf-8") \
        .replace("__ARTIFACT_ID__", artifact_id).replace("__VERSION__", version)
    (dest_dir / filename).write_text(content, encoding="utf-8")


def _write_app_manifest(dest_dir: Path, filename: str, app_name: str, version: str, deploy_postfix: str,
                        deploy_context_layout: str = "") -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    layout_entry = f',\n    "deployContextLayout": "{deploy_context_layout}"' if deploy_context_layout else ""
    content = _APP_DEPLOYMENT_DESCRIPTOR_PATH.read_text(encoding="utf-8") \
        .replace("__APP_NAME__", app_name).replace("__VERSION__", version) \
        .replace("__DEPLOY_POSTFIX__", deploy_postfix) \
        .replace("__DEPLOY_CONTEXT_LAYOUT__", layout_entry)
    (dest_dir / filename).write_text(content, encoding="utf-8")


def _build_app_chart_tgz(dest_dir: Path, app_name: str) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    chart_yaml = f"apiVersion: v2\nname: {app_name}\nversion: 1.0.0\n".encode()
    entry = tarfile.TarInfo(f"{app_name}/Chart.yaml")
    entry.size = len(chart_yaml)
    with tarfile.open(dest_dir / f"{app_name}-1.0.0.tgz", "w:gz") as tar:
        tar.addfile(entry, io.BytesIO(chart_yaml))


def _add_dir_to_zip(zf: zipfile.ZipFile, source_dir: Path, arc_prefix: str) -> None:
    for path in sorted(source_dir.rglob("*")):
        if path.is_file():
            zf.write(path, arcname=f"{arc_prefix}/{path.relative_to(source_dir).as_posix()}")


def _build_env_template_zip(dest_path: Path, *bundle_names: str) -> None:
    """Zip templates/ from the shared "common" fixtures plus each bundle's own files in order,
    mirroring the "{{ templates_dirs.common }}" split the templates themselves reference.
    Later bundles add to or replace files of earlier ones."""
    with zipfile.ZipFile(dest_path, "w") as z:
        _add_dir_to_zip(z, _MOCK_NEXUS_FIXTURES / "common", "templates")
        for bundle_name in bundle_names:
            _add_dir_to_zip(z, _MOCK_NEXUS_FIXTURES / bundle_name, "templates")


# Template Descriptor shared by the envTemplate.bgNsArtifacts.origin/peer mock artifacts. Both
# roles are byte-identical except for which BG Domain role they name - that difference is not
# optional duplication: render_config_env.py's _find_ns_config_by_name() looks up the
# role-specific namespace by matching this exact name against the common template's namespace
# name, so the origin artifact's namespace MUST be named "bss-origin" and the peer artifact's
# "bss-peer" for either to be picked up at all. Kept as one file (like the rest of mock_nexus/)
# with a __ROLE__ placeholder instead of two hand-copied fixture files.
_BG_ROLE_TEMPLATE_PATH = _MOCK_NEXUS_FIXTURES / "bg-role-template" / "env_templates" / "bdg-test.yml"


def _build_bg_role_zip(dest_path: Path, role: str) -> None:
    """Zip a single env_templates/bdg-test.yml, substituting the given BG Domain role ("origin"
    or "peer") into _BG_ROLE_TEMPLATE_PATH's __ROLE__ placeholder. No "common" merge is needed:
    this file's own "{{ templates_dirs.common }}" paths resolve against the
    separately-downloaded common artifact, not against this zip's own contents. Named
    "bdg-test.yml" (not "test.yml") to match the "bdg-test" envTemplate.name that the BGD
    sub-flow fixtures set, since find_env_template_in_dir() looks up the origin/peer manifest by
    that same basename."""
    content = _BG_ROLE_TEMPLATE_PATH.read_text(encoding="utf-8").replace("__ROLE__", role)
    with zipfile.ZipFile(dest_path, "w") as z:
        z.writestr("templates/env_templates/bdg-test.yml", content)


@pytest.fixture(scope="session", autouse=True)
def mock_nexus(tmp_path_factory):
    base_dir = tmp_path_factory.mktemp("mock_nexus")

    # "test-artifact:v1" - the default env template, used as-is by most scenarios and as the
    # BG Domain origin-side artifact in the BGD warmup scenarios.
    art_dir = base_dir / "release" / "org" / "test" / "test-artifact" / "v1"
    _write_maven_manifest(art_dir, "test-artifact-v1.json", "test-artifact", "v1")
    _build_env_template_zip(art_dir / "test-artifact-v1.zip", "default-env-template")

    # "placement-env-template:v1" - the default env template plus an AppDef whose content
    # depends on the environment name, so two environments render one definition name
    # differently. Used by the app_reg_defs_placement scenarios only.
    placement_dir = base_dir / "release" / "org" / "test" / "placement-env-template" / "v1"
    _write_maven_manifest(placement_dir, "placement-env-template-v1.json", "placement-env-template", "v1")
    _build_env_template_zip(placement_dir / "placement-env-template-v1.zip", "default-env-template", "placement-env-template")

    # "test-artifact:v2" - the BG Domain peer-side artifact pin used in the BGD warmup scenario,
    # deliberately a different version string from "test-artifact:v1" so the before/after sync
    # assertion is meaningful. Manifest only, no zip: warmup (bg_manage.py's
    # sync_bg_ns_artifacts) only ever compares/overwrites this string in env_definition.yml and
    # copies the *already-rendered* namespace directory on disk - it never downloads the
    # artifact. Confirmed by a full-suite run: zero HTTP requests for this path.
    art_v2_dir = base_dir / "release" / "org" / "test" / "test-artifact" / "v2"
    _write_maven_manifest(art_v2_dir, "test-artifact-v2.json", "test-artifact", "v2")

    # "origin-template:v1" / "peer-template:v1" - genuinely distinct Environment Template
    # artifacts (not just another version of test-artifact) referenced from
    # envTemplate.bgNsArtifacts.origin/peer. Proves the origin/peer sides of a BG Domain can
    # render structurally different namespace content, not just a different template version.
    for _role in ("origin", "peer"):
        _role_dir = base_dir / "release" / "org" / "test" / f"{_role}-template" / "v1"
        _write_maven_manifest(_role_dir, f"{_role}-template-v1.json", f"{_role}-template", "v1")
        _build_bg_role_zip(_role_dir / f"{_role}-template-v1.zip", _role)

    # "project-env-template:v1.2.3" - used by the env-inventory-generation and template-version
    # scenarios, where the artifact's own semantic version string is what's under test. Manifest
    # only, no zip: none of those scenarios render templates, so nothing ever downloads this
    # artifact either (confirmed the same way as test-artifact:v2 above).
    pet_dir = base_dir / "release" / "org" / "test" / "project-env-template" / "v1.2.3"
    _write_maven_manifest(pet_dir, "project-env-template-v1.2.3.json", "project-env-template", "v1.2.3")

    test_app_dir = base_dir / "release" / "com" / "test" / "test_app_artifact" / "1.0.0"
    _write_app_manifest(test_app_dir, "test_app_artifact-1.0.0.json", "test_app", "1.0.0", "dp1")

    # "test_app_artifact:1.2.3" - used by UC-CC-GI-2 (UniqForVersion generation directory).
    test_app_123_dir = base_dir / "release" / "com" / "test" / "test_app_artifact" / "1.2.3"
    _write_app_manifest(test_app_123_dir, "test_app_artifact-1.2.3.json", "test_app", "1.2.3", "core")

    test_app2_dir = base_dir / "release" / "com" / "test" / "test_app_2_artifact" / "2.0.0"
    _write_app_manifest(test_app2_dir, "test_app_2_artifact-2.0.0.json", "test_app_2", "2.0.0", "dp2")

    # "test-app:1.0" - deployment descriptor for app1:1.0 used by all bgd-sub-flows scenarios.
    # app1 AppDef (appdefs/app1.yml.j2) has groupId=org.test, artifactId=test-app.
    app1_dir = base_dir / "release" / "org" / "test" / "test-app" / "1.0"
    _write_app_manifest(app1_dir, "test-app-1.0.json", "app1", "1.0", "bss")

    snapshot_version = "1.0.0-20261027.123456-1"
    snapshot_dir = base_dir / "snapshot" / "org" / "test" / "test-app" / "1.0.0-SNAPSHOT"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    (snapshot_dir / "maven-metadata.xml").write_text(f"""\
<metadata>
  <versioning>
    <snapshotVersions>
      <snapshotVersion>
        <classifier></classifier>
        <extension>json</extension>
        <value>{snapshot_version}</value>
      </snapshotVersion>
    </snapshotVersions>
  </versioning>
</metadata>
""")
    _write_app_manifest(
        snapshot_dir,
        f"test-app-{snapshot_version}.json",
        "app1",
        "1.0.0-SNAPSHOT",
        "core",
    )
    _write_app_manifest(
        base_dir / "snapshot" / "org" / "test" / "test-app" / snapshot_version,
        f"test-app-{snapshot_version}.json",
        "app1",
        snapshot_version,
        "core",
    )

    crm_dir = base_dir / "release" / "org" / "test" / "crm" / "1.0"
    _write_app_manifest(crm_dir, "crm-1.0.json", "crm", "1.0", "bss")

    # "uc-cc-dd-compact:1.0" / "uc-cc-dd-full:1.0" - UC-CC-DD-1 with different deployContextLayout
    # values in dd metadata, proving the layout is chosen per application.
    _write_app_manifest(base_dir / "release" / "org" / "test" / "uc-cc-dd-compact" / "1.0",
                        "uc-cc-dd-compact-1.0.json", "uc-cc-dd-compact", "1.0", "core", "compact")
    _write_app_manifest(base_dir / "release" / "org" / "test" / "uc-cc-dd-full" / "1.0",
                        "uc-cc-dd-full-1.0.json", "uc-cc-dd-full", "1.0", "core", "full")

    # "app-vals:1.0" / "app-eso:1.0" - the two applications UC-EC-D-5 deploys side by side to prove
    # VALS and ESO references can coexist in one effective set. Their AppDefs
    # (ext-creds-template/appdefs/app-{vals,eso}.yml.j2) both use groupId=org.test with the
    # application name as artifactId, and each is deployed into its own namespace.
    for _app, _postfix in (("app-vals", "ns-vals"), ("app-eso", "ns-eso")):
        _app_dir = base_dir / "release" / "org" / "test" / _app / "1.0"
        _write_app_manifest(_app_dir, f"{_app}-1.0.json", _app, "1.0", _postfix)

    # "external-secrets-artifact:v1" - env template artifact for external credentials scenarios.
    ext_creds_dir = base_dir / "release" / "org" / "test" / "external-secrets-artifact" / "v1"
    _write_maven_manifest(ext_creds_dir, "external-secrets-artifact-v1.json", "external-secrets-artifact", "v1")
    _build_env_template_zip(ext_creds_dir / "external-secrets-artifact-v1.zip", "ext-creds-template")
        
    for _app in ("test_app", "test_app_2", "app1", "crm", "app-vals", "app-eso",
                 "uc-cc-dd-compact", "uc-cc-dd-full"):
        _build_app_chart_tgz(base_dir / "charts", _app)

    proc = subprocess.Popen([sys.executable, "cucumber_tests/mock_server.py", "8000", str(base_dir)])
    
    # Wait for the mock server to start
    for i in range(10):
        try:
            urllib.request.urlopen("http://localhost:8000/")
            break
        except Exception:
            time.sleep(0.5)
    else:
        print("MOCK SERVER FAILED TO START ON PORT 8000")

    yield
    proc.terminate()
    proc.wait()

@pytest.fixture
def workspace(tmp_path):
    return EnvGeneWorkspace(tmp_path)


_XFAIL_REASONS = {
    "xfail": "Known framework gap: ENVGENE_PROJECT is not validated by the orchestrator.",
    "xfail_cli_npe": (
        "Calculator CLI throws NullPointerException when the requested namespace is absent from "
        "the internal map (CliParameterParser.processAndSaveParameters / splitBgDomainParams). "
        "Affects BG-domain scenarios (dp_2, dp_4, dp_5) and non-BG no-match scenarios (dp_3, dp_6). "
        "dp_6 supplies two unmatched postfixes but hits the same generic NPE as the single-postfix "
        "cases - the parallel stream aborts on whichever one it reaches first, so neither postfix "
        "name ever appears in the error (verified against the real CLI 2026-10-07)."
    ),
    "xfail_cli_no_hierarchy_rule": (
        "Calculator CLI does not enforce the documented rule that Tenant-level parameters "
        "cannot reference Cloud- or Namespace-level parameters (doc-vs-code divergence)."
    ),
    "xfail_cli_no_context_rule": (
        "Calculator CLI does not enforce the documented rule that e2eParameters and "
        "technicalConfigurationParameters cannot cross-reference deployParameters "
        "(doc-vs-code divergence; caught directions: deployParameters->e2eParameters and "
        "deployParameters->technicalConfigurationParameters; uncaught: the reverse and all "
        "other cross-context directions)."
    ),
    "xfail_cli_type_not_transitive": (
        "Calculator CLI type preservation is not transitive across a chained macro reference: "
        "ExpressionLanguage.java preserves a value's type only when the sole reference points at an "
        "already-typed object in the merged binding (it reads the raw, unresolved referent and does "
        "not resolve transitively), so a chained integer reference through a String-valued "
        "intermediate macro collapses to a string (divergence D6)."
    ),
    "xfail_cr_no_affected_rotation": "Known bug: when the rotation target's credential has no other "
                                      "parameter referencing it, run_cred_rotation() raises "
                                      "'No affected parameters found' instead of rotating the target "
                                      "and completing with no report. docs/use-cases/credential-"
                                      "rotation.md already documents success-with-no-report as the "
                                      "target behavior (PR #1800), the code fix has not landed yet.",
    "xfail_cp_no_explicit_duplicate_check": "Known gap: find_passport_by_env_definition (via "
                                             "find_yaml_file) returns the first os.walk match for "
                                             "an explicitly named cloud passport with no duplicate "
                                             "check, unlike the auto-association path "
                                             "(findPassportInDefaultDirByName), which does raise on "
                                             "multiple matches. docs/use-cases/cloud-passport.md "
                                             "documents a duplicate-passport error for both paths.",
}


def pytest_bdd_apply_tag(tag, function):
    """Handle custom Gherkin tags as pytest marks."""
    if tag in _XFAIL_REASONS:
        marker = pytest.mark.xfail(reason=_XFAIL_REASONS[tag], strict=True)
        marker(function)
        return True
    return None