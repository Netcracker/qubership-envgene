# ADR-0014: Prefer GitLab instance pipeline conditions over GitHub workflow conditions

Status: Accepted

## Context

EnvGene instance pipelines can be delivered through GitHub workflows and GitLab CI. The public
GitHub workflow `github_workflows/instance-repo-pipeline/.github/workflows/Envgene.yml` is not kept
current for internal delivery. It schedules the `sync` job for every `GITLAB_DEPLOY` run where
`OPERATION_TYPE` is not `CLEAN`, while the current GitLab delivery template schedules `sync` only for
the deploy scenarios that really need ArgoCD sync: normal `DEPLOY` and `BGD` warmup.

The v2 instance report needs to know whether the `sync` job is scheduled so that `env-prepare` can
send `running` instead of `stop`. If `sync_scheduled()` follows the GitHub workflow, it predicts a
deploy job for operations where the internal GitLab pipeline does not create one, such as BGD
promote, commit, rollback, init-domain, and switch.

## Decision

For instance pipeline scheduling rules that EnvGene code needs to reproduce, the current GitLab CI
template has higher precedence than the public GitHub instance workflow.

- When the GitHub workflow and the GitLab delivery template disagree, treat the GitLab condition as
  the current behavior.
- Use GitHub workflow files only as public examples or legacy references, not as evidence of current
  delivery behavior.
- Keep EnvGene code aligned with the GitLab `sync` rule: `PIPELINE_TYPE` is `GITLAB_DEPLOY` and the
  operation is `DEPLOY`, or `BGD` with `BGD_OPERATION` equal to `warmup`.
- Document divergences instead of silently merging the two rules.

Rejected:

- Prefer the GitHub workflow, because it is not current for internal delivery and changes metrics
  behavior to predict sync jobs that the internal GitLab template does not create.
- Merge both rules by taking the broader condition, because that changes GitLab deploy behavior and
  requires a separate product decision and real BGD pipeline validation.
- Keep two source-specific scheduling rules in the report client, because the report needs one
  prediction of the job that actually runs in the current delivery path.

## Consequences

- Metrics reporting stays consistent with the actual internal GitLab pipeline behavior.
- GitHub workflow drift can remain unnoticed, so reviewers need to check the GitLab template when a
  CI condition matters.
- Future changes to GitLab `sync` scheduling need to update EnvGene code, docs, and tests together.
- The public GitHub instance workflow remains available for users, but it is not used to define
  current runtime behavior.
