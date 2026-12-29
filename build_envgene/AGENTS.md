# build_envgene — EnvGene Docker Image Build

Docker image `qubership-envgene` (`build_envgene/build/Dockerfile`). `COPY scripts/ /module/scripts/` ships the whole single-job pipeline tree (see `scripts/AGENTS.md`) into the image. `WORKDIR /module/scripts` is the container's entry point, running `pipeline/orchestrator.py`.

This directory only holds Docker build context (`build/Dockerfile`, `build/requirements.txt`, `build/pip.conf`, `build/constraint.txt`, `build/sources.list`) and the `workflows/` template. The Python scripts live in `scripts/`, see `scripts/AGENTS.md`.
