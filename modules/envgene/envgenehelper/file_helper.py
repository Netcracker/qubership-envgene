"""Facade. Code moved to envgene.files.ops; do not use in new code."""
import glob  # noqa: F401
import os  # noqa: F401
import re  # noqa: F401
import shutil  # noqa: F401
import tarfile  # noqa: F401
import time  # noqa: F401
import zipfile  # noqa: F401
from pathlib import Path  # noqa: F401
from typing import Callable  # noqa: F401

from envgene.files.ops import (  # noqa: F401
    _copy_single, _is_glob, check_dir_exist_and_create, check_dir_exists, check_file_exists, cleanup_dir,
    cleanup_dir_by_age, copy_path, delete_dir, delete_dir_if_exists, deleteFile, deleteFileIfExists, ensure_directory,
    extractNameFromDir, extractNameFromFile, extractNameWithExtensionFromFile, find_all_sub_dir, findAllFilesInDir,
    findFiles, get_all_files_in_dir, get_files_with_filter, get_parent_dir_for_dir, getAbsPath, getDirName,
    getParentDirName, getRelPath, identify_yaml_extension, is_dir_empty, is_glob, is_over_size_limit,
    is_source_path_valid, move_path, openFileAsString, unpack_archive, writeToFile,
)
