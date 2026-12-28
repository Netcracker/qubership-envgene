"""Run the evals of the agent skills on the skills and the AGENTS.md of this working tree.

Builds a temporary plugin from .apm/skills and the cases of this folder, and starts `claude plugin eval` on it.

    python devtools/skill-evals/run.py
    python devtools/skill-evals/run.py --agents old-AGENTS.md -- --case "sops-*" --runs 1
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = Path(__file__).resolve().parent / "cases"


def build_plugin(plugin: Path, agents: Path) -> None:
    manifest = plugin / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({"name": "envgene-skills", "version": "0.0.0",
                                    "description": "EnvGene skills under evaluation"}), encoding="utf-8")
    shutil.copytree(ROOT / ".apm" / "skills", plugin / "skills")
    shutil.copytree(CASES, plugin / "evals")
    # A run starts in an empty folder and may not read outside it. In a session AGENTS.md is always in the context,
    # so it goes into the prompt.
    rules = agents.read_text(encoding="utf-8")
    for prompt in (plugin / "evals").glob("*/prompt.md"):
        _, frontmatter, body = prompt.read_text(encoding="utf-8").split("---\n", 2)
        prompt.write_text(f"---\n{frontmatter}---\n\n<agents_md>\n{rules}\n</agents_md>\n{body}", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--agents", type=Path, default=ROOT / "AGENTS.md", help="AGENTS.md that the cases read")
    parser.add_argument("--model", default="sonnet", help="model that runs the cases (default: sonnet)")
    parser.add_argument("--output", type=Path, help="folder for the results and the report (default: a temporary one)")
    parser.add_argument("eval_args", nargs=argparse.REMAINDER, help="after --: arguments of `claude plugin eval`")
    args = parser.parse_args()
    extra = args.eval_args[1:] if args.eval_args[:1] == ["--"] else args.eval_args
    claude = shutil.which("claude")
    if not claude:
        sys.exit("claude is not on PATH")

    output = (args.output or Path(tempfile.mkdtemp(prefix="skill-evals-results-"))).resolve()
    with tempfile.TemporaryDirectory(prefix="skill-evals-") as folder:
        plugin = Path(folder) / "envgene-skills"
        build_plugin(plugin, args.agents)
        # The plugin is a copy of this repository, so it is trusted. No case needs a shell or writes a file.
        command = [claude, "plugin", "eval", str(plugin), "--trust-plugin", "--no-publish", "--ablation", "none",
                   "--concurrency", "4", "--model", args.model, "--output-dir", str(output), *extra]
        code = subprocess.run(command, check=False).returncode
    print(f"results: {output}")
    return code


if __name__ == "__main__":
    sys.exit(main())
