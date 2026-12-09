"""Facade. Code moved to envgene.files.ops, envgene.files.json and envgene.crypto.files; do not use in new code."""
import os  # noqa: F401
import json  # noqa: F401
import pathlib  # noqa: F401
from typing import Callable  # noqa: F401
from pathlib import Path  # noqa: F401

from envgene.common.logging import logger  # noqa: F401
from envgene.files.json import openJson  # noqa: F401
from envgene.files.ops import check_file_exists, get_files_with_filter, getRelPath, writeToFile  # noqa: F401
from envgene.crypto.files import is_cred_file  # noqa: F401
