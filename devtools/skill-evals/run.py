"""Run the regression cases of the agent skills, on the working tree or on an old revision.

Builds a temporary plugin from the skills and starts `claude plugin eval` on it. AGENTS.md goes into every prompt.

    python devtools/skill-evals/run.py envgene-verification
    python devtools/skill-evals/run.py envgene-verification --save
    python devtools/skill-evals/run.py envgene-verification --rev origin/main -- --case "sops-*" --runs 1
"""
import argparse
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = Path(__file__).resolve().parent
CASES = HOME / "cases"


def git(*arguments: str) -> bytes:
    return subprocess.check_output(["git", *arguments], cwd=ROOT)


def copy_sources(target: Path, rev: str | None) -> tuple[Path, Path]:
    """Return the skills folder and the AGENTS.md of the revision, or of the working tree."""
    if not rev:
        return ROOT / ".apm" / "skills", ROOT / "AGENTS.md"
    with tarfile.open(fileobj=BytesIO(git("archive", rev, ".apm/skills", "AGENTS.md"))) as archive:
        archive.extractall(target, filter="data")
    return target / ".apm" / "skills", target / "AGENTS.md"


def build_plugin(plugin: Path, skill: str, skills: Path, agents: Path, *, baseline: bool) -> None:
    manifest = plugin / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({"name": "envgene-skills", "version": "0.0.0",
                                    "description": "EnvGene skills under evaluation"}), encoding="utf-8")
    shutil.copytree(skills, plugin / "skills")
    if baseline:
        for folder in (plugin / "skills").glob("envgene-*"):
            shutil.rmtree(folder)
    shutil.copytree(CASES / skill, plugin / "evals")
    # A run starts in an empty folder and may not read outside it. In a session AGENTS.md is always in the context,
    # so it goes into the prompt.
    rules = agents.read_text(encoding="utf-8")
    for prompt in (plugin / "evals").glob("*/prompt.md"):
        _, frontmatter, body = prompt.read_text(encoding="utf-8").split("---\n", 2)
        prompt.write_text(f"---\n{frontmatter}---\n\n<agents_md>\n{rules}\n</agents_md>\n{body}", encoding="utf-8")


def save(skill: str, variant: str, model: str, result: dict) -> Path:
    """Write the scores to results/<skill>/<model>[-<variant>].md. A new run replaces the file."""
    lines = [f"# {skill}, {model}, {variant}", "",
             f"{result['startedAt'][:10]}, Claude Code {result['claudeVersion']}, ${result['costUsd']:.2f}.", "",
             "| Case | Passed runs | Failed checks |", "| --- | --- | --- |"]
    for case in result["cases"]:
        runs = case["arms"]["with"]
        failed = sorted({grader["name"] for run in runs for grader in run["graders"] if not grader["passed"]})
        lines.append(f"| `{case['name']}` | {sum(run['passed'] for run in runs)} of {len(runs)} | "
                     f"{', '.join(failed) or '-'} |")
    path = HOME / "results" / skill / (model + ("" if variant == "with the skill" else "-" + variant.split()[0]) + ".md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


def main() -> int:
    known = sorted(path.name for path in CASES.iterdir() if path.is_dir())
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("skill", choices=known, help="skill whose cases run")
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--baseline", action="store_true", help="run without the skills of the flow, to see what they add")
    variant.add_argument("--rev", help="take the skills and AGENTS.md from this Git revision")
    parser.add_argument("--model", default="sonnet", help="model that runs the cases (default: sonnet)")
    parser.add_argument("--save", action="store_true", help="write the scores to results/, to commit them")
    parser.add_argument("--output", type=Path, help="folder for the full report (default: a temporary one)")
    parser.add_argument("eval_args", nargs="*", help="after --: arguments of `claude plugin eval`")
    args = parser.parse_args()
    claude = shutil.which("claude")
    if not claude:
        sys.exit("claude is not on PATH")

    output = (args.output or Path(tempfile.mkdtemp(prefix="skill-evals-results-"))).resolve()
    with tempfile.TemporaryDirectory(prefix="skill-evals-") as folder:
        plugin = Path(folder) / "envgene-skills"
        skills, agents = copy_sources(Path(folder) / "revision", args.rev)
        build_plugin(plugin, args.skill, skills, agents, baseline=args.baseline)
        # The plugin is a copy of this repository, so it is trusted. No case needs a shell or writes a file.
        command = [claude, "plugin", "eval", str(plugin), "--trust-plugin", "--no-publish", "--ablation", "none",
                   "--concurrency", "4", "--model", args.model, "--output-dir", str(output), *args.eval_args]
        code = subprocess.run(command, check=False).returncode
    print(f"report: {output}")
    if args.save and code in (0, 1):
        result = json.loads((output / "aggregate-result.json").read_text(encoding="utf-8"))
        errors = {run["error"] for case in result["cases"] for run in case["arms"]["with"] if run["error"]}
        if errors:
            sys.exit(f"not saved, some runs did not finish: {'; '.join(sorted(errors))}")
        name = "baseline without the skills of the flow" if args.baseline else (
            f"{git('rev-parse', '--short=8', args.rev).decode().strip()} revision" if args.rev else "with the skill")
        print(f"saved: {save(args.skill, name, args.model, result)}")
    return code


if __name__ == "__main__":
    sys.exit(main())
