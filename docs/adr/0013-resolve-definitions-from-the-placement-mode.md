# ADR-0013: Resolve definitions from the single location the placement mode selects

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
- The per-environment pair is the specialization layer carrying an environment's own rendering, so it must win
  wherever that rendering exists.
- A location a mode does not publish to holds no definitions of the current run, so a consumer that falls back to it
  cannot be handed a copy the current run superseded.
- The default serves the repository that does not specialize, and a repository that specializes says so explicitly.

## Considered options

- **A. Single selected location with symmetric cleanup (chosen).** The pipeline computes the one location the mode
  selects and hands it to its own consumers. Each mode clears the location it does not publish to. Outside the
  pipeline, one fixed order reads the per-environment pair first and the root-level pair as the fallback.
- **B. Root-level pair first for every consumer.** One order for all consumers, root-level first, per-environment as
  the fallback, without regard to the mode.
- **C. One mode-blind order for internal and external consumers alike.** Every consumer, including the pipeline's own,
  searches both pairs in a fixed order.
- **D. Keep publishing both pairs and teach only the readers.** The write side stays as it is and the resolution rule
  changes.

## Decision outcome

Chosen: Option A, because the placement mode is a property of the committed repository layout, so the pipeline that
owns the mode is the only place that can say where the definitions are, and a consumer that never searches cannot
disagree with the run that wrote them.

The decision settles this model:

- The placement mode, `app_reg_defs_placement` in the instance repository configuration, selects the published
  locations, and its value is matched exactly, so a mis-cased or unknown value is rejected before any definition
  location changes.
- A run publishes to the locations its mode owns and removes its own definitions from the location it does not publish
  to, so a location a repository no longer uses holds no definition this run produced.
- A consumer inside the pipeline reads the location the pipeline computed for the mode. It does not read the placement
  mode and does not search a second location.
- A consumer outside the pipeline follows one order in every mode: the environment's own pair first, the root-level
  pair second. The symmetry rule is what makes that order safe.
- A definition the selected location does not hold fails the run, naming the definition and the location searched.
  Falling through to another location is not a fallback, it is a stale read.
- A repository that specializes a definition name across environments sets `env` or `dual` explicitly, because the
  root-level pair holds one rendering per name for the whole repository.

Worked example: two environments render `common-app` with a different registry host in each. Under `env` and under
`dual` each environment resolves its own host. Under `root` the shared file holds whichever rendering was written last
and the other is not retained, which is why `root` is not the mode for that repository.

## Pros and cons of the options

### Option A (chosen)

- Good, because an environment always resolves its own rendering, so a specialized definition cannot be answered with
  a sibling environment's version.
- Good, because the order an external consumer follows is the same in every mode, so a job that runs outside the
  pipeline needs no knowledge of the configuration.
- Good, because a missing definition fails the run instead of resolving from a location the run did not write.
- Neutral, because the mode, the locations and the clearing rule live in one place, so a future mode is added there
  rather than at every reader.
- Bad, because a repository switching from root-level publishing to per-environment publishing has a window in which
  an environment that is not yet rebuilt resolves nothing: the shared copy of a name goes as soon as the first
  environment producing it is rebuilt. Every environment must be rebuilt in one run.
- Bad, because publishing both pairs keeps two copies of every definition committed, and the root-level copy of a
  specialized name belongs to whichever environment wrote it last. That is why the read rule prefers the
  per-environment pair, and it is a cost only the symmetric clearing rule keeps from being visible.

### Option B

- Good, because it is one rule for every consumer and needs no clearing rule at all.
- Bad, because it answers an environment with the root-level copy whenever both exist, and for a specialized name that
  copy is another environment's rendering. It assumes the per-environment pair is a copy of the root-level pair, and
  it is not, it is the specialization layer.

### Option C

- Good, because a single order is simple to state and needs no per-consumer-kind split.
- Bad, because a pipeline consumer that searches a second location turns a write-side defect into a silent success. A
  definition missing from the location the mode selected would resolve from the other pair instead of failing, so the
  bug reaches the deployment.

### Option D

- Good, because nothing on the write side changes.
- Bad, because it cannot express a mode that publishes exactly one pair, which is what the placement modes are for.

## Consequences

- Positive: a definition name resolves to one location per environment per run, and a miss names the definition and
  the location searched.
- Positive: root-level publishing becomes the default, so a repository that does not specialize commits one pair and
  stops carrying duplicate definitions.
- Negative: the default change is breaking. An instance repository that relies on the per-environment pair must select
  its mode explicitly or lose those folders on its next run, and every end-to-end fixture that commits per-environment
  definitions needs a pin before the default flips.
- Negative: under `dual` the root-level copy of a specialized name is not the authoritative one, so a consumer reading
  the root-level pair directly sees a repository-wide file rather than its environment's rendering.
- Publishing both pairs stays an accepted value for a repository that specializes definitions while a consumer still
  reads the root-level pair. This change neither deprecates that mode nor schedules its removal, and it drops the
  earlier description of the per-environment pair as a backward-compatibility copy, which the specialization behavior
  contradicts.

## More information

- Behavior detail: [Application and Registry Definition](/docs/features/app-reg-defs.md), placement modes and
  per-environment specialization.
- Configuration surface: [EnvGene configuration files](/docs/envgene-configs.md).
- Change proposal and delta specs: pull request [#1989](https://github.com/Netcracker/qubership-envgene/pull/1989).
- Implementation: [#2007](https://github.com/Netcracker/qubership-envgene/issues/2007). End-to-end coverage:
  [#2008](https://github.com/Netcracker/qubership-envgene/issues/2008).
