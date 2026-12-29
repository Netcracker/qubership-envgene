import json
from pathlib import Path
from typing import Any


def openJson(file_path: str) -> Any:
    return json.loads(Path(file_path).read_text(encoding="utf-8"))
