# ADR-0017: Resolve definitions by one root-first order in every placement mode

Status: Accepted

## Context and problem statement

Effective Application and Registry Definitions are published into an instance repository in two shapes: a pair of
folders at the repository root shared by every environment, and a pair inside each environment. The placement mode
selects which shapes a run writes. Both shapes exist because they answer different needs. The per-environment pair
lets an environment publish its own version of a definition name, which a multi-site repository relies on when its
sites point the same application at different registries. The root-level pair gives consumers one repository-wide set
to read.

Publishing is the easy half. A consumer that resolves a definition name needs to know which pair to read, and the two
pairs can hold different content for one name. The root-level pair has no environment dimension, so when two
environments render the same name differently, the last run to write it owns the file for the whole repository. If
readers are left to search, two consumers can get different answers for one name inside a single run, and an
environment can silently receive another environment's rendering.

## Decision drivers

- One definition name resolves to one answer per environment within a run, so two consumers cannot disagree.
- A consumer outside the pipeline cannot know the placement mode, so it needs a rule that holds in every mode.
- One rule for consumers inside and outside the pipeline is simpler to state, implement and test than a split.
- A location a mode does not publish to holds no definitions at all, so a lookup cannot be handed a copy the current
  run superseded.
- The default serves the repository that does not specialize, and a repository that specializes says so explicitly.

## Considered options

- **A. Single selected location with an env-first external order.** The pipeline computes the one location the mode
  selects and hands it to its own consumers. Outside the pipeline, a fixed order reads the per-environment pair first
  and the root-level pair as the fallback.
- **B. Root-level pair first for every consumer, with whole-folder cleanup (chosen).** One order for all consumers,
  root-level first, per-environment as the fallback, without regard to the mode. Each mode removes the folders it does
  not publish to.
- **C. Per-environment pair first for every consumer.** One order for all consumers, per-environment first, root-level
  as the fallback.
- **D. Keep publishing both pairs and teach only the readers.** The write side stays as it is and the resolution rule
  changes.

## Decision outcome

Chosen: Option B, because one order that ignores the mode serves consumers inside and outside the pipeline alike, and
whole-folder cleanup leaves the root-level pair absent under `env`, so the fallback reaches the environment's own
rendering.

The decision settles this model:

- The placement mode, `app_reg_defs_placement` in the instance repository configuration, selects the published
  locations.
- A run publishes to the locations its mode owns and removes the folders it does not publish to. `root` removes the
  per-environment pair, and `env` removes the root-level `appdefs/` and `regdefs/` folders entirely, including files the
  run did not produce.
- Every consumer follows one order in every mode: the root-level pair first, the environment's own pair second. No
  consumer reads the placement mode to choose the order.
- A definition neither location holds fails the run, naming the definition and both locations searched.
- A repository that specializes a definition name across environments sets `env` explicitly, because the root-level
  pair holds one rendering per name for the whole repository. A git conflict on that write fails the run, but not every
  difference raises one.

Worked example: two environments render `common-app` with a different registry host in each. Under `env` each
environment resolves its own host. Under `root` and under `dual` both write one shared file. The run fails when git
reports a conflict on it, and otherwise the file ends up with content that is wrong for at least one of them, which is
why `env` is the mode for that repository.

## Pros and cons of the options

### Option A

- Good, because an environment that publishes its own pair always resolves its own rendering, even when the root-level
  copy differs.
- Good, because a definition missing from the selected location fails the run instead of resolving from the other one.
- Bad, because it needs two rules, one for consumers inside the pipeline and one for consumers outside it.

### Option B (chosen)

- Good, because it is one rule for every consumer in every mode, so a job outside the pipeline needs no knowledge of the
  configuration.
- Good, because removing whole folders leaves no leftover root-level file, including one no template or override
  produces any more.
- Bad, because under `dual` it answers with the root-level copy, so a name that environments render differently is not
  served by that mode. Such a repository uses `env`.
- Bad, because a fallback can hide a write-side defect: a definition missing from one location resolves from the other.
- Bad, because a repository switching from root-level to per-environment publishing has a window in which an environment
  that is not yet rebuilt resolves nothing: the root-level folders go as soon as the first environment is rebuilt. Every
  environment must be rebuilt in one run.

### Option C

- Good, because it is also one rule, and it prefers the environment's own rendering under `dual`.
- Bad, because it makes the per-environment pair the primary source, while the default mode publishes only the
  root-level pair.

### Option D

- Good, because nothing on the write side changes.
- Bad, because it cannot express a mode that publishes exactly one pair, which is what the placement modes are for.

## Consequences

- Positive: every consumer resolves a definition name by the same order, and a miss names the definition and both
  locations searched.
- Positive: root-level publishing becomes the default, so a repository that does not specialize commits one pair and
  stops carrying duplicate definitions.
- Negative: the default change is breaking. An instance repository that relies on the per-environment pair must select
  its mode explicitly or lose those folders on its next run, and every end-to-end fixture that commits per-environment
  definitions needs a pin before the default flips.
- Negative: under `root` and `dual` a definition name two environments render differently cannot be carried in the
  root-level pair. Such a repository must move that name to `env`.
- Negative: a divergent rendering is detected only through a git conflict, and the pipeline does not compare renderings.
  Without a conflict the run succeeds, and the root-first order hands the resulting file to every environment. This
  happens when only one environment changes the committed file, when two environments change non-adjacent lines of it,
  and when environments run in separate pipelines. The limitation is accepted, because `root` and `dual` are meant for
  repositories that do not specialize names. The cases are described in
  [Undetected divergence](/docs/features/app-reg-defs.md#undetected-divergence).
- Publishing both pairs stays an accepted value for a repository whose consumers read both layouts and whose
  environments render each name the same. This change neither deprecates that mode nor schedules its removal, and it
  drops the earlier description of the per-environment pair as a backward-compatibility copy.

## More information

- Behavior detail: [Application and Registry Definition](/docs/features/app-reg-defs.md), placement modes and
  per-environment specialization.
- Configuration surface: [EnvGene configuration files](/docs/envgene-configs.md).
- Change proposal and delta specs: pull request [#1989](https://github.com/Netcracker/qubership-envgene/pull/1989).
- Implementation: [#2007](https://github.com/Netcracker/qubership-envgene/issues/2007). End-to-end coverage:
  [#2008](https://github.com/Netcracker/qubership-envgene/issues/2008).
