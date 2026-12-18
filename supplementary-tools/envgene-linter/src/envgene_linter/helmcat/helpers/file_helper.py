from __future__ import annotations

import os
import zipfile
from pathlib import Path


def getAbsPath(path: str) -> str:
    return os.path.abspath(path)


def check_file_exists(file_path: str) -> bool:
    return Path(file_path).is_file()


def openFileAsString(file_path: str) -> str:
    return Path(file_path).read_text(encoding="utf-8")


def writeToFile(file_path: str, contents: str) -> None:
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")


def unzip_file(zip_path: str, extract_path: str | None = None) -> str:
    destination = Path(extract_path or Path(zip_path).parent).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            target = (destination / member.filename).resolve()
            if destination not in target.parents and target != destination:
                raise ValueError(f"Unsafe path in ZIP archive: {member.filename}")
        archive.extractall(destination)
    return str(destination)
