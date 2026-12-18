"""Compare a performance scenario on the base and on the head of a change, and print its ledger row.

Checks out the base in a temporary git worktree, then runs the scenario script of the head on both trees,
alternating base and head, `--runs` times each. Each tree is put on PYTHONPATH (the root, `scripts/` and
every package under `modules/`), so the scenario imports the code of that tree; packages that are installed,
such as the common library, are shared. Prints the medians and the `perf` row for the ledger, and exits 1 when
the head is slower than the base by more than `--budget` percent, or sends more requests than the base by more than
`--budget` percent. The time varies from run to run; the number of requests to the local registry does not, so it
catches a change that multiplies the requests even when the time is within the noise.

    python devtools/perf/compare.py --base origin/main
    python devtools/perf/compare.py --base origin/main --budget 10 -- --tls --chart-kb 4096
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = {"artifact-resolution": Path(__file__).resolve().parent / "artifact_resolution.py"}


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True).stdout.strip()


def python_path(tree: Path) -> str:
    paths = [tree, tree / "scripts"]
    modules = tree / "modules"
    for module in sorted(modules.iterdir()) if modules.is_dir() else []:
        if module.is_dir():
            paths.append(module)
            if (module / "src").is_dir():
                paths.append(module / "src")
    inherited = os.environ.get("PYTHONPATH")
    return os.pathsep.join([str(p) for p in paths] + ([inherited] if inherited else []))


def run(script: Path, tree: Path, scenario_args: list[str]) -> dict:
    env = {**os.environ, "PYTHONPATH": python_path(tree)}
    result = subprocess.run([sys.executable, str(script), *scenario_args], cwd=tempfile.gettempdir(), env=env,
                            capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"scenario failed on {tree} (exit {result.returncode}):\n{result.stderr[-4000:]}")
    return json.loads(result.stdout.strip().splitlines()[-1])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/main", help="git ref of the base (default: origin/main)")
    parser.add_argument("--scenario", default="artifact-resolution", choices=sorted(SCENARIOS))
    parser.add_argument("--runs", type=int, default=5, help="runs of each tree; the median counts (default: 5)")
    parser.add_argument("--budget", type=float, default=10.0,
                        help="percent the head may be slower than the base (default: 10)")
    parser.add_argument("scenario_args", nargs=argparse.REMAINDER, help="after --: arguments of the scenario")
    args = parser.parse_args()
    scenario_args = args.scenario_args[1:] if args.scenario_args[:1] == ["--"] else args.scenario_args

    base_sha = git("rev-parse", "--short", args.base)
    head_sha = git("rev-parse", "--short", "HEAD")
    # Untracked files count too: a new module that is not committed yet is imported from the head tree.
    dirty = bool(git("status", "--porcelain"))
    script = SCENARIOS[args.scenario]
    with tempfile.TemporaryDirectory(prefix="perf-base-") as base_tree:
        git("worktree", "add", "--detach", base_tree, args.base)
        try:
            samples = {"base": [], "head": []}
            for _ in range(args.runs):
                samples["base"].append(run(script, Path(base_tree), scenario_args))
                samples["head"].append(run(script, ROOT, scenario_args))
        finally:
            git("worktree", "remove", "--force", base_tree)

    base = statistics.median(s["seconds"] for s in samples["base"])
    head = statistics.median(s["seconds"] for s in samples["head"])
    delta = (head - base) / base * 100 if base else 0.0
    base_requests = statistics.median(s["requests"] for s in samples["base"])
    head_requests = statistics.median(s["requests"] for s in samples["head"])
    requests_delta = (head_requests - base_requests) / base_requests * 100 if base_requests else 0.0
    last = samples["head"][-1]
    setup = (f"{last['applications']} apps in {last['registries']} registries, {last['latency'] * 1000:.0f} ms, "
             f"{last['chart_kb']} KB charts{', TLS' if last['tls'] else ''}")
    for name in ("base", "head"):
        runs = ", ".join(f"{s['seconds']:.2f}" for s in samples[name])
        print(f"{name}: median {statistics.median(s['seconds'] for s in samples[name]):.2f} s ({runs}); "
              f"{samples[name][-1]['requests']} requests, {samples[name][-1]['connections']} connections")
    head_ref = f"{head_sha} + uncommitted" if dirty else head_sha
    print(f"perf {args.scenario}: base {base:.2f} s, {base_requests:g} requests @ {base_sha}, "
          f"head {head:.2f} s ({delta:+.0f}%), {head_requests:g} requests ({requests_delta:+.0f}%), "
          f"budget {args.budget:g}% ({setup}) @ {head_ref}")
    limit = 1 + args.budget / 100
    sys.exit(1 if head > base * limit or head_requests > base_requests * limit else 0)


if __name__ == "__main__":
    main()
