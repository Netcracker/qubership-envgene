"""Read applications from a Solution Descriptor or a Delta Solution Descriptor.

The files are ``sd.yaml``, ``sd.yml``, ``delta_sd.yaml``, and ``delta_sd.yml``, plus any other
``.yaml`` or ``.yml`` file in the same ``Inventory/solution-descriptor`` directory.
Each application is ``applications[].version`` in ``App:Ver`` form and its ``deployPostfix``.
The schema version at the top of the file is not used.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

SD_DIRECTORY = Path("Inventory") / "solution-descriptor"
NO_APPLICATIONS = "solution descriptor has no applications list"
BAD_APP_VERSION = "solution descriptor application version is not App:Ver"


class SolutionDescriptorReadError(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class SolutionApplication:
    name: str
    version: str
    deploy_postfix: str | None
    source: Path


def descriptor_paths(environment: Path) -> list[Path]:
    """Return ``.yaml`` and ``.yml`` descriptors for one environment, yaml names first."""
    directory = environment / SD_DIRECTORY
    yaml_files = sorted(path for path in directory.glob("*.yaml") if path.is_file())
    yml_files = sorted(path for path in directory.glob("*.yml") if path.is_file())
    return yaml_files + yml_files


def read_applications(document: object, source: Path) -> list[SolutionApplication]:
    """Read ``applications[].version`` and ``deployPostfix``. Ignore any schema version."""
    applications = document.get("applications") if isinstance(document, dict) else None
    if not isinstance(applications, list):
        raise SolutionDescriptorReadError(NO_APPLICATIONS)
    found: list[SolutionApplication] = []
    for item in applications:
        if not isinstance(item, dict) or not isinstance(item.get("version"), str) or ":" not in item["version"]:
            raise SolutionDescriptorReadError(BAD_APP_VERSION)
        name, version = item["version"].split(":", 1)
        name, version = name.strip(), version.strip()
        if not name or not version:
            raise SolutionDescriptorReadError(BAD_APP_VERSION)
        postfix = item.get("deployPostfix")
        found.append(
            SolutionApplication(
                name,
                version,
                str(postfix) if postfix is not None else None,
                source,
            )
        )
    return found
