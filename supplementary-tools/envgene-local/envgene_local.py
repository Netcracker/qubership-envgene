#!/usr/bin/env python3
"""Run EnvGene locally in the published master image. Today: render the effective set via the ENV_BUILDER flow.

EnvGene is parameterized by environment variables, exactly as in CI. This tool mounts the instance repository
and passes EnvGene variables straight through, so the only tool-specific input is where the repository lives on
disk. Pass EnvGene variables with --env KEY=VAL or an --env-file dotenv. ENV_NAMES selects the environment and
is read back from that env to locate the output.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_IMAGE = "ghcr.io/netcracker/qubership-envgene:latest"

# Set by the tool so the local run matches the pipeline's env-build-then-calculate flow. Overridable via --env.
DEFAULT_CONTAINER_ENV = {
    "IS_LOCAL_DEV_TEST_ENVGENE": "true",
    "ENV_BUILDER": "true",
    "GENERATE_EFFECTIVE_SET": "true",
}

# Sensitive variables forwarded from the host environment when set, so secrets stay off the command line.
FORWARDED_HOST_ENV = ("ENVGENE_AGE_PRIVATE_KEY", "PUBLIC_AGE_KEYS")


class RenderError(RuntimeError):
    """Expected input or render failure."""


def parse_env_pairs(pairs: list[str]) -> dict[str, str]:
    """Turn a list of ``KEY=VAL`` strings into a dict."""
    env: dict[str, str] = {}
    for pair in pairs:
        if "=" not in pair:
            raise RenderError(f"--env expects KEY=VAL, got {pair!r}")
        key, value = pair.split("=", 1)
        env[key.strip()] = value
    return env


def load_env_file(path: Path) -> dict[str, str]:
    """Read a dotenv file of ``KEY=VAL`` lines, skipping blanks and ``#`` comments."""
    if not path.is_file():
        raise RenderError(f"env file not found: {path}")
    env: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise RenderError(f"env file line is not KEY=VAL: {line!r}")
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip()
    return env


def build_container_env(
    env_file: Path | None,
    env_pairs: list[str] | None,
    host_env: dict[str, str],
) -> dict[str, str]:
    """Merge the container environment: tool defaults, forwarded host secrets, the env file, then --env pairs.

    CI_PROJECT_DIR is fixed to the mount point and wins over everything.
    """
    env = dict(DEFAULT_CONTAINER_ENV)
    for key in FORWARDED_HOST_ENV:
        if host_env.get(key):
            env[key] = host_env[key]
    if env_file:
        env.update(load_env_file(env_file))
    env.update(parse_env_pairs(env_pairs or []))
    env["CI_PROJECT_DIR"] = "/repo"
    return env


def parsed_env_names(container_env: dict[str, str]) -> list[tuple[str, str]]:
    """Read ENV_NAMES from the container env and split it into (cluster, environment) pairs."""
    raw = container_env.get("ENV_NAMES")
    if not raw:
        raise RenderError("ENV_NAMES is required; pass it via --env ENV_NAMES=<cluster>/<env> or --env-file")
    envs: list[tuple[str, str]] = []
    for token in raw.split(","):
        token = token.strip()
        if "/" not in token:
            raise RenderError(f"ENV_NAMES entry must be <cluster>/<env>, got {token!r}")
        cluster, env = token.split("/", 1)
        envs.append((cluster, env))
    return envs


def effective_set_path(instance_repo: Path, cluster: str, env: str) -> Path:
    """Single-environment output, written in the mounted tree."""
    return instance_repo / "environments" / cluster / env / "effective-set"


def build_render_command(
    instance_repo: Path,
    container_env: dict[str, str],
    image: str,
    *,
    docker_platform: str | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Return the docker argv and the container env for one run.

    FULL_ENV_NAME is set from the single ENV_NAMES entry so the orchestrator runs the single-environment path.
    """
    env = dict(container_env)
    cluster, environment = parsed_env_names(env)[0]
    env["FULL_ENV_NAME"] = f"{cluster}/{environment}"

    argv = ["docker", "run", "--rm"]
    if docker_platform:
        argv += ["--platform", docker_platform]
    argv += ["-v", f"{instance_repo}:/repo:rw"]
    for key, value in env.items():
        argv += ["-e", f"{key}={value}"]
    argv += [image, "python", "-m", "pipeline.orchestrator"]
    return argv, env


def _run(argv: list[str]) -> None:
    result = subprocess.run(argv)
    if result.returncode != 0:
        raise RenderError(f"command failed ({result.returncode}): {' '.join(argv)}")


def render(
    instance_repo: Path | str = ".",
    *,
    env_file: Path | None = None,
    env_pairs: list[str] | None = None,
    image: str = DEFAULT_IMAGE,
    pull: bool = True,
    docker_platform: str | None = None,
    host_env: dict[str, str] | None = None,
) -> Path:
    """Render the effective set for the one environment in ENV_NAMES, in a single container. Returns its path.

    One environment per run. A multi-valued ENV_NAMES is rejected with a clear error.
    """
    instance_repo = Path(instance_repo).resolve()
    host_env = os.environ if host_env is None else host_env
    container_env = build_container_env(env_file, env_pairs, host_env)
    envs = parsed_env_names(container_env)
    if len(envs) != 1:
        raise RenderError(
            f"envgene-local renders one environment per run, but ENV_NAMES has {len(envs)}. "
            "Pass a single <cluster>/<env> and run again per environment."
        )
    cluster, environment = envs[0]

    env_dir = instance_repo / "environments" / cluster / environment
    if not env_dir.is_dir():
        raise RenderError(f"environment directory missing: {env_dir}")

    if pull:
        _run(["docker", "pull", image])

    argv, _ = build_render_command(instance_repo, container_env, image, docker_platform=docker_platform)
    _run(argv)

    output = effective_set_path(instance_repo, cluster, environment)
    if not output.is_dir():
        raise RenderError(f"effective set was not produced at {output}")
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run EnvGene locally in the published master image (currently: render the effective set)."
    )
    parser.add_argument(
        "instance_repo", nargs="?", default=".", type=Path, help="Instance repository path (default: current dir)."
    )
    parser.add_argument(
        "--env", action="append", dest="env_pairs", metavar="KEY=VAL",
        help="An EnvGene variable, repeatable. ENV_NAMES=<cluster>/<env> is required here or in --env-file.",
    )
    parser.add_argument("--env-file", type=Path, help="A dotenv file of EnvGene variables.")
    parser.add_argument("--image", default=DEFAULT_IMAGE, help=f"Image ref (default: {DEFAULT_IMAGE}).")
    parser.add_argument("--no-pull", action="store_true", help="Use the local image, do not docker pull.")
    parser.add_argument("--platform", dest="docker_platform", help="Force docker --platform (e.g. linux/amd64).")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output = render(
            args.instance_repo,
            env_file=args.env_file,
            env_pairs=args.env_pairs,
            image=args.image,
            pull=not args.no_pull,
            docker_platform=args.docker_platform,
        )
    except RenderError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"Effective set: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
