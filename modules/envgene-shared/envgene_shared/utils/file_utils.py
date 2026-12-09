"""Facade for envgene.files.ops and envgene.files.json; is_cred_file still lives here."""
import os  # noqa: F401
import json  # noqa: F401
import pathlib  # noqa: F401
from typing import Callable  # noqa: F401
from pathlib import Path

from envgene.common.logging import logger  # noqa: F401
from envgene.files.json import openJson  # noqa: F401
from envgene.files.ops import check_file_exists, get_files_with_filter, getRelPath, writeToFile  # noqa: F401
from envgene_shared.utils.constants import *


def is_cred_file(fp: str) -> bool:
    file_path = Path(fp)
    name = file_path.name
    name_without_ext = file_path.stem
    parent_dirs = file_path.parent
    if not VALID_EXTENSIONS.search(name):
        return False
    if not any(part.lower() in TARGET_PARENT_DIRS for part in parent_dirs.parts):
        return False
    if TARGET_REGEX.search(name_without_ext) or any(
        part.lower() in TARGET_DIRS for part in parent_dirs.parts
    ):
        return True
    
    return False
