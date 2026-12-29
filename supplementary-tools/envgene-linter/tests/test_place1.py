import pytest

from envgene_linter.discovery import build_index
from envgene_linter.effective import ALL_LAYERS, LOWER_LAYERS, SITE_LAYERS, compute
from envgene_linter.engine import run_check
from envgene_linter.model import Action, Category, Layer, Scope
from envgene_linter.passport import build_catalogs
from envgene_linter.rules.place1 import check
from envgene_linter.yamlio import load


@pytest.fixture
def place1_enabled(monkeypatch):
    from envgene_linter import rule_config
    monkeypatch.setitem(rule_config.RULE_ENABLED, "PLACE-1", True)


def _place1(repo):
    index = build_index(repo.root)
    full = {env.full_name: compute(index, env, ALL_LAYERS) for env in index.environments}
    lower = {env.full_name: compute(index, env, LOWER_LAYERS) for env in index.environments}
    site = {env.full_name: compute(index, env, SITE_LAYERS) for env in index.environments}
    return check(index, full, lower, site)


def test_value_repeated_in_every_environment_should_move_to_the_cluster(repo):
    repo.env("cluster-01", "env-01", deploy={"cloud": ["env-params"]})
    repo.env("cluster-01", "env-02", deploy={"cloud": ["env-params"]})
    repo.env_paramset("cluster-01", "env-01", "env-params", {"MONITORING_URL": "https://m.example.com"})
    repo.env_paramset("cluster-01", "env-02", "env-params", {"MONITORING_URL": "https://m.example.com"})
    findings = _place1(repo)
    assert len(findings) == 1
    assert findings[0].key == "MONITORING_URL"
    assert findings[0].rule == "PLACE-1"
    assert findings[0].path.parts[-4] == "env-01"
    assert "environments/cluster-01/parameters/" in findings[0].hint
    assert len(findings[0].related) == 2
    assert findings[0].message == (
        "Key MONITORING_URL has the same value in 2 environments of cluster cluster-01."
    )
    assert findings[0].hint == (
        "Move MONITORING_URL to environments/cluster-01/parameters/ "
        "and remove the environment copies."
    )
    loaded = load(findings[0].path)
    _, col = loaded.position(("parameters", "MONITORING_URL"))
    assert findings[0].column == col
    assert findings[0].issue_type.value == "Warning"
    assert findings[0].action.value == "Fix"
    assert len(findings[0].locations) == 2
    assert findings[0].locations[0].path == findings[0].path
    paths = {item.path.name for item in findings[0].locations}
    assert paths == {"env-params.yml"}
    env_dirs = {item.path.parts[-4] for item in findings[0].locations}
    assert env_dirs == {"env-01", "env-02"}


def test_differing_values_are_a_genuine_difference(repo):
    repo.env("cluster-01", "env-01", deploy={"cloud": ["env-params"]})
    repo.env("cluster-01", "env-02", deploy={"cloud": ["env-params"]})
    repo.env_paramset("cluster-01", "env-01", "env-params", {"REPLICAS": 2})
    repo.env_paramset("cluster-01", "env-02", "env-params", {"REPLICAS": 3})
    assert _place1(repo) == []


def test_a_single_environment_is_not_enough(repo):
    repo.env("cluster-01", "env-01", deploy={"cloud": ["env-params"]})
    repo.env_paramset("cluster-01", "env-01", "env-params", {"REPLICAS": 2})
    assert _place1(repo) == []


def test_environments_that_do_not_resolve_the_scope_are_not_participants(repo):
    repo.env("cluster-01", "env-01", deploy={"cloud": ["env-params"]})
    repo.env("cluster-01", "env-02", deploy={"cloud": ["env-params"]})
    repo.env("cluster-01", "env-03")
    repo.env_paramset("cluster-01", "env-01", "env-params", {"REPLICAS": 2})
    repo.env_paramset("cluster-01", "env-02", "env-params", {"REPLICAS": 2})
    assert len(_place1(repo)) == 1


def test_plain_restatement_is_not_place1(repo):
    repo.env("cluster-01", "env-01", deploy={"cloud": ["shared", "env-params"]})
    repo.env("cluster-01", "env-02", deploy={"cloud": ["shared", "env-params"]})
    repo.cluster_paramset("cluster-01", "shared", {"KEY": "same"})
    repo.env_paramset("cluster-01", "env-01", "env-params", {"KEY": "same"})
    repo.env_paramset("cluster-01", "env-02", "env-params", {"KEY": "same"})
    assert _place1(repo) == []


def test_stale_cluster_value_overridden_identically_everywhere(repo):
    repo.env("cluster-01", "env-01", deploy={"cloud": ["shared", "env-params"]})
    repo.env("cluster-01", "env-02", deploy={"cloud": ["shared", "env-params"]})
    repo.cluster_paramset("cluster-01", "shared", {"KEY": "stale"})
    repo.env_paramset("cluster-01", "env-01", "env-params", {"KEY": "current"})
    repo.env_paramset("cluster-01", "env-02", "env-params", {"KEY": "current"})
    assert [item.key for item in _place1(repo)] == ["KEY"]


def test_value_repeated_in_every_cluster_should_move_to_the_repository(repo):
    for cluster in ("cluster-01", "cluster-02"):
        repo.env(cluster, "env-01", e2e={"cloud": ["cloud-params"]})
        repo.cluster_paramset(cluster, "cloud-params", {"E2E_BASE_URL": "https://e2e.example.com"})
    findings = _place1(repo)
    assert len(findings) == 1
    assert findings[0].key == "E2E_BASE_URL"
    assert findings[0].scope.startswith("repository ")
    assert findings[0].message == "Key E2E_BASE_URL has the same value in 2 clusters."
    assert findings[0].hint == (
        "Move E2E_BASE_URL to a repository paramset and remove the cluster copies."
    )
    assert len(findings[0].locations) == 2


def test_disagreeing_clusters_do_not_hoist(repo):
    repo.env("cluster-01", "env-01", e2e={"cloud": ["cloud-params"]})
    repo.cluster_paramset("cluster-01", "cloud-params", {"KEY": "same"})
    repo.env("cluster-02", "env-01", e2e={"cloud": ["cloud-params"]})
    repo.cluster_paramset("cluster-02", "cloud-params", {"KEY": "different"})
    assert _place1(repo) == []


def test_cluster_file_shadowing_site_file_makes_both_cluster_keys_hoistable(repo):
    repo.site_paramset("cloud", {"COMMON_FROM_SITE": "shared"})
    for cluster in ("cluster-01", "cluster-02"):
        repo.env(cluster, "env-01", deploy={"cloud": ["cloud"]})
        repo.cluster_paramset(
            cluster, "cloud", {"COMMON_FROM_SITE": "shared", "CLUSTER_ONLY": "same"}
        )
    findings = _place1(repo)
    assert [item.key for item in findings] == ["CLUSTER_ONLY", "COMMON_FROM_SITE"]
    index = build_index(repo.root)
    env = index.environments[0]
    site = compute(index, env, SITE_LAYERS)
    scope = Scope("cloud", Category.DEPLOY)
    assert site.get(scope, ("COMMON_FROM_SITE",)) is None


def test_catalog_key_is_not_hoisted_to_cluster(repo):
    repo.env("cluster-01", "env-01", deploy={"cloud": ["env-params"]})
    repo.env("cluster-01", "env-02", deploy={"cloud": ["env-params"]})
    repo.env_paramset("cluster-01", "env-01", "env-params", {"DBAAS_AGGREGATOR_ADDRESS": "https://dbaas.example"})
    repo.env_paramset("cluster-01", "env-02", "env-params", {"DBAAS_AGGREGATOR_ADDRESS": "https://dbaas.example"})
    index = build_index(repo.root)
    full = {env.full_name: compute(index, env, ALL_LAYERS) for env in index.environments}
    lower = {env.full_name: compute(index, env, LOWER_LAYERS) for env in index.environments}
    site = {env.full_name: compute(index, env, SITE_LAYERS) for env in index.environments}
    findings = check(index, full, lower, site, build_catalogs(index))
    assert findings == []


def test_catalog_key_is_not_hoisted_to_repository(repo):
    for cluster in ("cluster-01", "cluster-02"):
        repo.env(cluster, "env-01", deploy={"cloud": ["cloud-params"]})
        repo.cluster_paramset(cluster, "cloud-params", {"DBAAS_AGGREGATOR_ADDRESS": "https://dbaas.example"})
    index = build_index(repo.root)
    full = {env.full_name: compute(index, env, ALL_LAYERS) for env in index.environments}
    lower = {env.full_name: compute(index, env, LOWER_LAYERS) for env in index.environments}
    site = {env.full_name: compute(index, env, SITE_LAYERS) for env in index.environments}
    findings = check(index, full, lower, site, build_catalogs(index))
    assert findings == []


@pytest.mark.parametrize(('first', 'second'), [
    ('true', '1'), ('false', '0'), ('1', '1.0'), ('[true]', '[1]'), ('[false]', '[0]'),
])
@pytest.mark.parametrize('shared_layer', ['cluster', 'repository'])
def test_equal_python_values_with_different_yaml_types_are_not_hoisted(repo, first, second, shared_layer):
    for number, value in enumerate((first, second), 1):
        cluster = 'c' if shared_layer == 'cluster' else f'c{number}'
        env = f'e{number}'
        repo.env(cluster, env, deploy={'cloud': ['selected']})
        if shared_layer == 'cluster':
            repo.env_paramset(cluster, env, 'selected', {'KEY': value})
        else:
            repo.cluster_paramset(cluster, 'selected', {'KEY': value})
    assert _place1(repo) == []


def test_a_typed_difference_from_lower_layer_is_still_a_place1_contribution(repo):
    repo.cluster_paramset('c', 'base', {'KEY': '1'})
    for env in ('a', 'b'):
        repo.env('c', env, deploy={'cloud': ['base', 'local']})
        repo.env_paramset('c', env, 'local', {'KEY': 'true'})
    assert [finding.key for finding in _place1(repo)] == ['KEY']


def test_string_quote_style_does_not_block_hoisting(repo):
    for env, value in [('a', 'info'), ('b', '"info"')]:
        repo.env('c', env, deploy={'cloud': ['selected']})
        repo.env_paramset('c', env, 'selected', {'KEY': value})
    assert [finding.key for finding in _place1(repo)] == ['KEY']


def _shared_clusters(repo, *, artifact="app-templates:1.0.0"):
    for cluster in ("cluster-01", "cluster-02"):
        repo.env(cluster, "env-01", deploy={"cloud": ["cloud-params"]}, artifact=artifact)
        repo.cluster_paramset(cluster, "cloud-params", {"SHARED_URL": "https://shared.example"})


def test_repository_promotion_waits_while_the_same_key_is_a_template_candidate(repo, place1_enabled):
    _shared_clusters(repo)
    result = run_check(repo.root)
    place1 = [item for item in result.findings if item.rule == "PLACE-1" and item.key == "SHARED_URL"]
    place12 = [item for item in result.findings if item.rule == "PLACE-12" and "SHARED_URL" in item.key]
    assert len(place1) == 1 and len(place12) == 1
    assert place1[0].scope.startswith("repository ")
    assert place1[0].action is Action.REVIEW
    assert place1[0].message == "Key SHARED_URL has the same value in 2 clusters."
    assert place1[0].hint == (
        "Decide whether SHARED_URL belongs in the template before moving it "
        "to a repository paramset and removing the cluster copies."
    )


def test_repository_promotion_stays_a_fix_without_a_template_candidate(repo, place1_enabled):
    _shared_clusters(repo, artifact=None)
    result = run_check(repo.root)
    place1 = [item for item in result.findings if item.rule == "PLACE-1" and item.key == "SHARED_URL"]
    assert len(place1) == 1
    assert place1[0].action is Action.FIX
    assert not any(item.rule == "PLACE-12" for item in result.findings)


def test_same_files_list_their_parameters_together(repo, place1_enabled):
    for cluster in ("cluster-01", "cluster-02"):
        repo.env(cluster, "env-01", deploy={"cloud": ["cloud-params", "other-params"]})
        repo.cluster_paramset(
            cluster,
            "cloud-params",
            {"ALPHA": "shared", "BETA": "shared"},
        )
        repo.cluster_paramset(cluster, "other-params", {"GAMMA": "shared"})
    result = run_check(repo.root)
    place1 = [item for item in result.findings if item.rule == "PLACE-1"]
    grouped = next(item for item in place1 if "ALPHA" in item.key and "BETA" in item.key)
    separate = [item for item in place1 if item.key == "GAMMA"]
    assert len(place1) == 2
    assert separate
    assert grouped.message == "Keys ALPHA and BETA have the same value in 2 clusters."
    assert grouped.hint == (
        "Move ALPHA and BETA to a repository paramset and remove the cluster copies."
    )
    assert len(grouped.file_locations()) == 2
    assert {loc.path.name for loc in grouped.file_locations()} == {"cloud-params.yml"}


def test_cluster_promotion_stays_a_fix_while_a_template_candidate_is_open(repo, place1_enabled):
    for cluster in ("cluster-01", "cluster-02"):
        for env in ("env-01", "env-02"):
            repo.env(cluster, env, deploy={"cloud": ["env-params"]}, artifact="app-templates:1.0.0")
            repo.env_paramset(cluster, env, "env-params", {"SHARED_URL": "https://shared.example"})
    result = run_check(repo.root)
    cluster_moves = [
        item for item in result.findings
        if item.rule == "PLACE-1" and item.key == "SHARED_URL" and not item.scope.startswith("repository ")
    ]
    assert len(cluster_moves) == 2
    assert all(item.action is Action.FIX for item in cluster_moves)
    assert any(item.rule == "PLACE-12" and "SHARED_URL" in item.key for item in result.findings)
