"""Report findings that share a file and differ by parameter as one card."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from .model import Action, Finding, Location

_RULES = frozenset({"PLACE-2", "PLACE-4", "PLACE-6", "SEC-1", "SEC-3", "VAL-4"})


def _names(keys: list[str]) -> str:
    if len(keys) == 2:
        return f"{keys[0]} and {keys[1]}"
    return ", ".join(keys[:-1]) + f", and {keys[-1]}"


def _quoted(keys: list[str]) -> str:
    return _names([repr(key) for key in keys])


def _ranked(items: list[Finding]) -> list[Finding]:
    return sorted(
        items,
        key=lambda item: (min((loc.line, loc.column) for loc in item.file_locations()), item.key),
    )


def _one_location_per_file(items: list[Finding]) -> tuple[Location, ...]:
    chosen: dict = {}
    for item in items:
        for loc in item.file_locations():
            current = chosen.get(loc.path.resolve())
            if current is None or (loc.line, loc.column) < (current.line, current.column):
                chosen[loc.path.resolve()] = loc
    return tuple(sorted(chosen.values(), key=lambda loc: (loc.path.as_posix(), loc.line, loc.column)))


def _identity(item: Finding):
    if item.rule not in _RULES:
        return None
    files = tuple(sorted(loc.path.resolve() for loc in item.file_locations()))
    kind = (item.message,) if item.rule == "VAL-4" else ()
    return (item.rule, item.scope, item.action, item.issue_type, files, kind)


def compact_parameter_cards(findings: list[Finding]) -> list[Finding]:
    """List parameters from the same file in one finding when the key is the only difference."""
    groups: dict[tuple, list[Finding]] = defaultdict(list)
    order: list[Finding | tuple] = []
    for item in findings:
        identity = _identity(item)
        if identity is None:
            order.append(item)
            continue
        if identity not in groups:
            order.append(identity)
        groups[identity].append(item)
    compacted: list[Finding] = []
    for entry in order:
        if isinstance(entry, Finding):
            compacted.append(entry)
            continue
        members = groups[entry]
        if len(members) == 1 or len({item.key for item in members}) != len(members):
            compacted.extend(members)
            continue
        compacted.append(_merge(members))
    return compacted


def _merge(items: list[Finding]) -> Finding:
    ranked = _ranked(items)
    keys = [item.key for item in ranked]
    names = _names(keys)
    sample = ranked[0]
    message, hint = _text(sample, keys, names)
    locations = _one_location_per_file(ranked)
    primary = locations[0]
    related = tuple(f"{item.key}: {note}" for item in ranked for note in item.related)
    return replace(
        sample,
        path=primary.path,
        line=primary.line,
        column=primary.column,
        key=", ".join(keys),
        message=message,
        hint=hint,
        related=related,
        locations=locations,
    )


def _text(sample: Finding, keys: list[str], names: str) -> tuple[str, str]:
    if sample.rule == "PLACE-2" and sample.action is Action.REVIEW:
        return (
            "Cannot confirm that removing these parameters preserves all known local consumers: "
            f"{names}.",
            sample.hint,
        )
    if sample.rule == "PLACE-2":
        rest = sample.message.split(f"Key {sample.key} ", 1)[1]
        rest = rest.replace("repeats the lower-layer value.", "repeat the lower-layer value.")
        return (
            f"Keys {names} {rest}",
            f"Remove each of {names} from this file, or change the value if the override is intentional.",
        )
    if sample.rule == "PLACE-4":
        return (
            f"{names} are Cloud Passport contract keys; do not store them in a ParameterSet.",
            "Move "
            f"{names} to the cluster cloud-passport, or to this environment's "
            "cloud-passport if the value is an override.",
        )
    if sample.rule == "PLACE-6":
        labels = _names([f"envSpecificE2EParamsets.{key}" for key in keys])
        return (
            f"{names} are not the Cloud; pipeline ParameterSets must bind under "
            "envSpecificE2EParamsets.cloud.",
            f"Move the {labels} lists to cloud.",
        )
    if sample.rule == "SEC-1":
        return (
            f"Parameters {_quoted(keys)} have a literal value and a secret-like name.",
            sample.hint,
        )
    if sample.rule == "SEC-3":
        return (
            f"Runtime parameters {_quoted(keys)} contain a Credential reference.",
            sample.hint,
        )
    kind = sample.message.removeprefix("Parameter value contains a ").removesuffix(
        " encoded as a string."
    )
    return (
        f"Parameters {_quoted(keys)} contain a {kind} encoded as a string.",
        sample.hint,
    )
