from pathlib import Path
from typing import Any

import yaml


def openYaml(file_path: str) -> Any:
    return yaml.safe_load(Path(file_path).read_text(encoding="utf-8"))
