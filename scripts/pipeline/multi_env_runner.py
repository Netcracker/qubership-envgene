import json
import os
import shutil
import subprocess
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from envgene_shared.utils.logger import logger
from envgenehelper.business_helper import get_cluster_name_from_full_name, get_environment_name_from_full_name
from envgenehelper.git_helper import ROOT_DEFINITION_COLLISION_REPORT_DIR
from envgenehelper.repo_paths import get_sparse_checkout_paths
from publish_artifacts.publish_artifacts import artifacts_output_root
from pipeline.metrics_collector_activity import completion_root

_MAX_FAN_OUT_WORKERS = 3


def _worktree_path(base_dir: Path, full_env_name: str) -> Path:
    cluster_name = get_cluster_name_from_full_name(full_env_name)
    env_name = get_environment_name_from_full_name(full_env_name)
    return base_dir / "tmp" / "worktrees" / cluster_name / env_name


def _create_worktree(base_repo: Path, worktree_path: Path, commit_sha: str) -> None:
    if worktree_path.exists():
        _remove_worktree(base_repo, worktree_path)
    worktree_path.parent.mkdir(parents=True, exist_ok=True)
    logger.info(f"Creating worktree for {worktree_path.name} at {worktree_path}")
    subprocess.run(
        ["git", "worktree", "add", "--detach", str(worktree_path), commit_sha],
        cwd=base_repo,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _remove_worktree(base_repo: Path, worktree_path: Path) -> None:
    if not worktree_path.exists():
        return
    logger.info(f"Removing worktree at {worktree_path}")
    try:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(worktree_path)],
            cwd=base_repo,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.CalledProcessError:
        shutil.rmtree(worktree_path, ignore_errors=True)
        subprocess.run(
            ["git", "worktree", "prune"],
            cwd=base_repo,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )


def _collision_report_dir() -> Path:
    return Path(os.getenv("CI_PROJECT_DIR", os.getcwd())) / "tmp" / "root-definition-collisions"


def _child_env_for(worktree_path: Path, full_env_name: str, artifacts_output_dir: Path) -> dict[str, str]:
    cluster_name = get_cluster_name_from_full_name(full_env_name)
    env_name = get_environment_name_from_full_name(full_env_name)
    child = dict(os.environ)
    child["METRICS_COLLECTOR_RESULTS_ROOT"] = str(completion_root())
    child["CI_PROJECT_DIR"] = str(worktree_path)
    child["ENV_NAMES"] = full_env_name
    child["FULL_ENV_NAME"] = full_env_name
    child["CLUSTER_NAME"] = cluster_name
    child["ENVIRONMENT_NAME"] = env_name
    child["ARTIFACTS_OUTPUT_DIR"] = str(artifacts_output_dir)
    child["ENVGENE_FAN_OUT_CHILD"] = "1"
    child[ROOT_DEFINITION_COLLISION_REPORT_DIR] = str(_collision_report_dir())
    return child


def _sparse_checkout_worktree(worktree_path: Path, full_env_name: str) -> None:
    paths = get_sparse_checkout_paths(full_env_name)
    logger.info(f"git sparse-checkout set ({len(paths)} paths) in worktree {worktree_path}")
    subprocess.run(
        ["git", "sparse-checkout", "init", "--cone"],
        cwd=worktree_path,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    subprocess.run(
        ["git", "sparse-checkout", "set", *paths],
        cwd=worktree_path,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    subprocess.run(
        ["git", "read-tree", "-mu", "HEAD"],
        cwd=worktree_path,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _run_child_subprocess(
    full_env_name: str, worktree_path: Path, logs_dir: Path, artifacts_output_dir: Path
) -> int:
    log_file_name = full_env_name.replace("/", "_") + ".log"
    log_path = logs_dir / log_file_name
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.info(
        f"========== START: multi-env child {full_env_name} (log: {log_path}) =========="
    )
    proc = subprocess.Popen(
        [sys.executable, "-m", "pipeline.orchestrator"],
        env=_child_env_for(worktree_path, full_env_name, artifacts_output_dir),
        cwd=worktree_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert proc.stdout is not None
    prefix = f"[{full_env_name}] "
    with log_path.open("w", encoding="utf-8") as log_file:
        for line in proc.stdout:
            log_file.write(line)
            log_file.flush()
            sys.stderr.write(f"{prefix}{line}")
            sys.stderr.flush()
    returncode = proc.wait()

    if returncode != 0:
        logger.error(
            f"Pipeline failed for {full_env_name} with exit code {returncode}"
        )
    else:
        logger.info(
            f"========== END: multi-env child {full_env_name} - SUCCESS =========="
        )
    return returncode


def _log_root_definition_collisions(collision_report_dir: Path) -> None:
    if not collision_report_dir.is_dir():
        return
    collisions: set[str] = set()
    for report in collision_report_dir.glob("*.json"):
        collisions.update(json.loads(report.read_text(encoding="utf-8")))
    if collisions:
        logger.warning(
            "Repository root definitions rendered differently across environments and collided at the "
            f"repository root, the rendering committed last is kept: {', '.join(sorted(collisions))}"
        )


def run_multi_env_pipeline(env_names: Sequence[str]) -> int:
    base_repo = Path(os.getenv("CI_PROJECT_DIR", os.getcwd()))
    main_path = base_repo
    commit_sha = os.getenv("CI_COMMIT_SHA", "HEAD")
    failed: list[str] = []
    env_to_worktree: dict[str, Path] = {}

    logs_dir = main_path / "tmp" / "logs"
    shutil.rmtree(logs_dir, ignore_errors=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    for full_env_name in env_names:
        worktree_path = _worktree_path(base_repo, full_env_name)
        env_to_worktree[full_env_name] = worktree_path
        _create_worktree(base_repo, worktree_path, commit_sha)
        _sparse_checkout_worktree(worktree_path, full_env_name)

    max_workers = min(len(env_names), _MAX_FAN_OUT_WORKERS)
    logger.info(
        f"ENV_NAMES contains {len(env_names)} environments; "
        f"running parallel subprocess fan-out (max_workers={max_workers})"
    )

    artifacts_output_dir = artifacts_output_root(base_repo)
    collision_report_dir = _collision_report_dir()
    shutil.rmtree(collision_report_dir, ignore_errors=True)

    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(
                    _run_child_subprocess,
                    full_env_name,
                    worktree_path,
                    logs_dir,
                    artifacts_output_dir,
                ): full_env_name
                for full_env_name, worktree_path in env_to_worktree.items()
            }
            for future in as_completed(futures):
                full_env_name = futures[future]
                try:
                    returncode = future.result()
                except Exception:
                    logger.exception(f"Failed to run pipeline for {full_env_name}")
                    returncode = 1
                if returncode != 0:
                    failed.append(full_env_name)
                cluster_name = get_cluster_name_from_full_name(full_env_name)
                env_name = get_environment_name_from_full_name(full_env_name)
                log_src = main_path / "tmp" / "logs" / f"{cluster_name}_{env_name}.log"
                if log_src.exists():
                    log_name = f"FAILED_{log_src.name}" if returncode != 0 else log_src.name
                    log_dest = artifacts_output_dir / "logs" / log_name
                    log_dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(log_src, log_dest)
        _log_root_definition_collisions(collision_report_dir)
    finally:
        for worktree_path in env_to_worktree.values():
            _remove_worktree(base_repo, worktree_path)
        shutil.rmtree(collision_report_dir, ignore_errors=True)

    if failed:
        logger.error(f"Multi-env pipeline finished with failures: {', '.join(failed)}")
        return 1

    logger.info("Multi-env pipeline finished successfully for all environments")
    return 0
