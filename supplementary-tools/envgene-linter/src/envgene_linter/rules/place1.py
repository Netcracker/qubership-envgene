"""PLACE-1: highest correct layer (SHOULD). See docs/algorithms/place1.md."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from ..effective import EffectiveLeaf, EnvEffective
from ..model import Action, ClusterModel, Finding, Layer, Location, RepoIndex, Scope, Severity
from ..passport import Catalogs
from ..rulemeta import RULES
from ..yaml_values import equal

MIN_AGREEMENT = 2
Contribution = dict[Scope, dict[tuple, EffectiveLeaf]]
_REPOSITORY_HINT = "Move {key} to a repository paramset and remove the cluster copies."
_TEMPLATE_FIRST_HINT = (
    "Decide whether {key} belongs in the template before moving it "
    "to a repository paramset and removing the cluster copies."
)


def _locations_from_owners(owners: list[tuple[str, EffectiveLeaf]]) -> tuple[Location, ...]:
    seen: set[tuple[str, int, int]] = set()
    out: list[Location] = []
    for _, owned in owners:
        line, column = owned.provenance.position
        path = owned.provenance.file.path
        marker = (str(path), line, column)
        if marker in seen:
            continue
        seen.add(marker)
        out.append(Location(path, line, column))
    return tuple(out)


def check(
    index: RepoIndex,
    full: dict[str, EnvEffective],
    lower: dict[str, EnvEffective],
    site: dict[str, EnvEffective],
    catalogs: Catalogs | None = None,
) -> list[Finding]:
    return [
        *_hoist_to_cluster(index, full, lower, catalogs),
        *_hoist_to_repository(index, lower, site, catalogs),
    ]


def _hoist_to_cluster(
    index: RepoIndex,
    full: dict[str, EnvEffective],
    lower: dict[str, EnvEffective],
    catalogs: Catalogs | None = None,
) -> list[Finding]:
    findings: list[Finding] = []
    for cluster in index.clusters.values():
        groups: list[tuple[str, Contribution]] = []
        for env in sorted(cluster.environments, key=lambda item: item.name):
            higher = full.get(env.full_name)
            below = lower.get(env.full_name)
            if higher is None or below is None:
                continue
            skip_keys = catalogs.env.get(env.full_name, frozenset()) if catalogs else frozenset()
            groups.append((env.full_name, _authored_at(higher, below, Layer.ENVIRONMENT, skip_keys)))
        meta = RULES["PLACE-1"]
        for scope, leaf, owners in _shared_across(groups, MIN_AGREEMENT):
            line, column = leaf.provenance.position
            findings.append(
                Finding(
                    rule="PLACE-1",
                    severity=Severity.WARNING,
                    path=leaf.provenance.file.path,
                    line=line,
                    column=column,
                    issue_type=meta.default_issue_type,
                    action=meta.default_action,
                    key=leaf.key,
                    scope=f"{cluster.name} {scope}",
                    message=(
                        f"Key {leaf.key} has the same value in {len(owners)} environments "
                        f"of cluster {cluster.name}."
                    ),
                    hint=(
                        f"Move {leaf.key} to environments/{cluster.name}/parameters/ "
                        f"and remove the environment copies."
                    ),
                    related=tuple(f"{name}: {owned.provenance.describe()}" for name, owned in owners),
                    locations=_locations_from_owners(owners),
                )
            )
    return findings


def _hoist_to_repository(
    index: RepoIndex,
    lower: dict[str, EnvEffective],
    site: dict[str, EnvEffective],
    catalogs: Catalogs | None = None,
) -> list[Finding]:
    groups: list[tuple[str, Contribution]] = []
    for cluster in index.clusters.values():
        if not cluster.environments:
            continue
        groups.append((cluster.name, _cluster_contribution(cluster, lower, site, catalogs)))
    findings: list[Finding] = []
    meta = RULES["PLACE-1"]
    for scope, leaf, owners in _shared_across(groups, MIN_AGREEMENT):
        line, column = leaf.provenance.position
        findings.append(
            Finding(
                rule="PLACE-1",
                severity=Severity.WARNING,
                path=leaf.provenance.file.path,
                line=line,
                column=column,
                issue_type=meta.default_issue_type,
                action=meta.default_action,
                key=leaf.key,
                scope=f"repository {scope}",
                message=f"Key {leaf.key} has the same value in {len(owners)} clusters.",
                hint=_REPOSITORY_HINT.format(key=leaf.key),
                related=tuple(f"{name}: {owned.provenance.describe()}" for name, owned in owners),
                locations=_locations_from_owners(owners),
            )
        )
    return findings


def _key_list(keys: list[str]) -> str:
    if len(keys) == 1:
        return keys[0]
    if len(keys) == 2:
        return f"{keys[0]} and {keys[1]}"
    return ", ".join(keys[:-1]) + f", and {keys[-1]}"


def _merge_place1(items: list[Finding]) -> Finding:
    ranked = sorted(
        items,
        key=lambda item: (min((loc.line, loc.column) for loc in item.file_locations()), item.key),
    )
    keys = [item.key for item in ranked]
    names = _key_list(keys)
    tail = ranked[0].message.split(" has the same value in ", 1)[1]
    prefix = "Keys"
    chosen: dict[Path, Location] = {}
    for item in ranked:
        for loc in item.file_locations():
            current = chosen.get(loc.path.resolve())
            if current is None or (loc.line, loc.column) < (current.line, current.column):
                chosen[loc.path.resolve()] = loc
    locations = tuple(sorted(chosen.values(), key=lambda loc: (loc.path.as_posix(), loc.line, loc.column)))
    primary = locations[0]
    sample = ranked[0]
    if sample.scope.startswith("repository ") and sample.action is Action.REVIEW:
        hint = (
            f"Decide whether {names} belong in the template before moving them "
            "to a repository paramset and removing the cluster copies."
        )
    elif sample.scope.startswith("repository "):
        hint = f"Move {names} to a repository paramset and remove the cluster copies."
    else:
        hint = f"Move {names} to {sample.hint.split(' to ', 1)[1]}"
    return replace(
        sample,
        path=primary.path,
        line=primary.line,
        column=primary.column,
        key=", ".join(keys),
        message=f"{prefix} {names} have the same value in {tail}",
        hint=hint,
        related=tuple(note for item in ranked for note in item.related),
        locations=locations,
    )


def compact_shared_files(findings: list[Finding]) -> list[Finding]:
    """List parameters from the same PLACE-1 files in one finding."""
    groups: dict[tuple, list[Finding]] = defaultdict(list)
    identities: list[tuple | None] = []
    for item in findings:
        if item.rule != "PLACE-1":
            identities.append(None)
            continue
        identity = (
            item.scope,
            item.action,
            tuple(sorted(loc.path.resolve() for loc in item.file_locations())),
        )
        groups[identity].append(item)
        identities.append(identity)
    emitted: set[tuple] = set()
    compacted: list[Finding] = []
    for item, identity in zip(findings, identities, strict=True):
        if identity is None:
            compacted.append(item)
            continue
        if identity in emitted:
            continue
        emitted.add(identity)
        members = groups[identity]
        compacted.append(members[0] if len(members) == 1 else _merge_place1(members))
    return compacted


def defer_repository_promotion(findings: list[Finding]) -> list[Finding]:
    """Keep a repository promotion, but review it while a template candidate is open."""
    template_keys = {
        key
        for item in findings
        if item.rule == "PLACE-12"
        for key in (part.strip() for part in item.key.split(","))
        if key
    }
    if not template_keys:
        return findings
    deferred: list[Finding] = []
    for item in findings:
        if item.rule == "PLACE-1" and item.scope.startswith("repository ") and item.key in template_keys:
            deferred.append(
                replace(
                    item,
                    action=Action.REVIEW,
                    hint=_TEMPLATE_FIRST_HINT.format(key=item.key),
                )
            )
        else:
            deferred.append(item)
    return deferred


def _authored_at(
    higher: EnvEffective,
    below_map: EnvEffective,
    layer: Layer,
    skip_keys: frozenset[str] = frozenset(),
) -> Contribution:
    contribution: Contribution = defaultdict(dict)
    for scope, mapping in higher.scopes.items():
        for path, leaf in mapping.items():
            if leaf.provenance.layer is not layer:
                continue
            if skip_keys and (str(leaf.path[0]) if leaf.path else leaf.key) in skip_keys:
                continue
            below = below_map.get(scope, path)
            if below is not None and equal(below.value, leaf.value) is True:
                continue
            contribution[scope][path] = leaf
    return dict(contribution)


def _cluster_contribution(
    cluster: ClusterModel,
    lower: dict[str, EnvEffective],
    site: dict[str, EnvEffective],
    catalogs: Catalogs | None = None,
) -> Contribution:
    skip_keys = catalogs.cluster.get(cluster.name, frozenset()) if catalogs else frozenset()
    merged: Contribution = defaultdict(dict)
    conflicting: set[tuple[Scope, tuple]] = set()
    for env in sorted(cluster.environments, key=lambda item: item.name):
        below = lower.get(env.full_name)
        repo_only = site.get(env.full_name)
        if below is None or repo_only is None:
            continue
        for scope, mapping in _authored_at(below, repo_only, Layer.CLUSTER, skip_keys).items():
            for path, leaf in mapping.items():
                existing = merged[scope].get(path)
                if existing is not None and equal(existing.value, leaf.value) is not True:
                    conflicting.add((scope, path))
                merged[scope].setdefault(path, leaf)
    for scope, path in conflicting:
        merged[scope].pop(path, None)
    return {scope: mapping for scope, mapping in merged.items() if mapping}


def _shared_across(
    groups: list[tuple[str, Contribution]], minimum: int
) -> list[tuple[Scope, EffectiveLeaf, list[tuple[str, EffectiveLeaf]]]]:
    by_scope: dict[Scope, list[tuple[str, dict[tuple, EffectiveLeaf]]]] = defaultdict(list)
    for name, contribution in groups:
        for scope, mapping in contribution.items():
            by_scope[scope].append((name, mapping))
    shared: list[tuple[Scope, EffectiveLeaf, list[tuple[str, EffectiveLeaf]]]] = []
    for scope in sorted(by_scope, key=str):
        participants = by_scope[scope]
        if len(participants) < minimum:
            continue
        common = set(participants[0][1])
        for _, mapping in participants[1:]:
            common &= set(mapping)
        for path in sorted(common):
            owners = [(name, mapping[path]) for name, mapping in participants]
            first = owners[0][1].value
            if any(equal(owned.value, first) is not True for _, owned in owners[1:]):
                continue
            shared.append((scope, owners[0][1], owners))
    return shared
