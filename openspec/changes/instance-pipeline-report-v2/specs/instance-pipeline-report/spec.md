# Spec Delta

## Purpose

This capability defines the structured report the EnvGene instance pipeline emits to the Metrics Collector -
its pipeline, stage, and step levels, the source of each reported parameter, the pipeline and stage timings,
the status model and its rollup, and how the report is emitted across a run.

## ADDED Requirements

### Requirement: The reported version names the image the run executed in

The technical version of every report event SHALL be the version the instance project pins,
`ENVGENE_VERSION`, unless the image the job runs in names a different version: then the report SHALL name the
version of that image and the job log SHALL carry a warning. Failing to read the image SHALL NOT fail the run
and SHALL fall back to `ENVGENE_VERSION`.

#### Scenario: The run image is replaced outside the project file

- **WHEN** a run executes in an image whose tag differs from the pinned `ENVGENE_VERSION`, because the image
  was replaced as a pipeline or project variable
- **THEN** the report names the tag of the image the job ran in and the job log carries a warning naming both

#### Scenario: The image and the pinned version agree

- **WHEN** the tag of the job image equals `ENVGENE_VERSION`, as in a run that uses the template as written
- **THEN** the report names that version and the job log carries no warning

#### Scenario: No version is pinned

- **WHEN** `ENVGENE_VERSION` is unset and the job image names a tag
- **THEN** the report names the tag of the image and the job log carries a warning

#### Scenario: The image carries no tag

- **WHEN** the CI job image is pinned by digest or carries no tag at all
- **THEN** the report names `ENVGENE_VERSION` and the job log carries a warning that the image carries no tag

#### Scenario: The run has no CI job image

- **WHEN** the run has no CI job image, for example a local or a GitHub Actions run
- **THEN** the report names `ENVGENE_VERSION` and the job log carries no warning

#### Scenario: The image cannot be read

- **WHEN** reading the version out of the job image fails
- **THEN** the report names `ENVGENE_VERSION`, the job log carries a warning, and the run continues

### Requirement: Report groups steps under per-job stages

The report SHALL carry a list of stages, one per pipeline job, where each stage has a frame - its name, the
job id and URL, status, start time, finish time, and duration - and its own content, and the env-prepare
job's steps appear as the content of the env-prepare stage rather than at the top of the report.

#### Scenario: A run with env-prepare and deploy

- **WHEN** the pipeline runs env-prepare and the deploy job and the report is emitted
- **THEN** the report carries an env-prepare stage and a sync stage, each with its frame, and the
  env-prepare stage carries the step list

### Requirement: Each reported parameter carries its source

Each parameter in the report SHALL carry a source that names whether the value arrived as a pipeline input
or was filled from a default.

#### Scenario: A parameter set by a pipeline input

- **WHEN** a reported parameter was set by a pipeline input
- **THEN** its entry in the report names the source as a pipeline input

#### Scenario: A parameter filled from a default

- **WHEN** a reported parameter was not set by an input and was filled from a default
- **THEN** its entry in the report names the source as a default

#### Scenario: A parameter passed with an empty value

- **WHEN** a pipeline input arrives with an empty value
- **THEN** the report treats it as not passed - it carries the default as a default-sourced value, or omits
  the parameter when it has no default

#### Scenario: A default computed from other parameters

- **WHEN** a parameter was not passed and the pipeline computed its value from other parameters
- **THEN** its entry names the source as a default, and the parameters it was computed from appear as
  their own entries

### Requirement: Each reported parameter carries the value before normalization

Each passed parameter in the report SHALL carry the value as the user passed it, before the pipeline
normalizes it.

#### Scenario: A flag passed in a non-canonical form

- **WHEN** the user passes a flag as `True`
- **THEN** the report carries `True` for that parameter, not the normalized `true`

### Requirement: Report carries pipeline and stage timings

The report SHALL carry a start time, a finish time, and a duration at the pipeline level and at each stage,
alongside the per-step durations the report already carries. Both ends SHALL come from the GitLab server
clock, and the duration SHALL be negative when the finish time precedes the start time.

#### Scenario: A completed run

- **WHEN** the pipeline has completed and the stop report is emitted
- **THEN** the report carries a start time, finish time, and duration at the pipeline level and at each
  stage

#### Scenario: The clocks behind the two ends

- **WHEN** a stage is finished and GitLab answers the request for its time
- **THEN** the start time and the finish time are both GitLab server times, so a runner whose clock is hours
  off still yields the duration GitLab shows

#### Scenario: GitLab gives no time

- **WHEN** the GitLab answer carries no `Date` header or GitLab is unreachable
- **THEN** the finish time is the runner clock and the job log carries a warning

#### Scenario: The finish time precedes the start time

- **WHEN** the finish time is earlier than the start time
- **THEN** the report carries a negative duration for that level and logs a warning, because the two clocks
  that stamped the times disagree

### Requirement: Pipeline status is the rollup of its stages

The pipeline status SHALL be the rollup of its stage statuses - failed when any stage failed, otherwise
cancelled when any stage was cancelled, otherwise unknown when any stage is unknown, otherwise success -
with skipped and not-started stages not affecting the result, and the event status SHALL mirror the
pipeline status. The pipeline SHALL NOT report a skipped status.

#### Scenario: A stage failed

- **WHEN** any stage in the run has a failed status
- **THEN** the pipeline status and the event status are failed

#### Scenario: A stage was cancelled and none failed

- **WHEN** a stage was cancelled and no stage failed
- **THEN** the pipeline status and the event status are cancelled

#### Scenario: A stage is skipped and the rest succeeded

- **WHEN** one stage is skipped and every other stage succeeded
- **THEN** the pipeline status and the event status are success

### Requirement: Report is emitted as a growing payload across the run

The report SHALL be emitted as start, running, and stop events that each carry the whole report filled so
far, starting at the first job and stopping at the last job.

#### Scenario: A run with a deploy job

- **WHEN** the pipeline runs env-prepare followed by the deploy job
- **THEN** a start event is emitted as env-prepare begins, a running event as env-prepare finishes, a
  running event as the deploy job begins, and a stop event as the deploy job finishes, each carrying the
  whole report filled so far

#### Scenario: A run with no deploy job

- **WHEN** the pipeline runs env-prepare and no deploy job is scheduled
- **THEN** a start event is emitted as env-prepare begins and a stop event as env-prepare finishes, with no
  running event

### Requirement: Report identifies itself as the instance-pipeline report at version two

The report SHALL identify itself as the instance-pipeline report at version two, and SHALL be carried as
schemaless event data so the collector accepts the event unchanged.

#### Scenario: A report is emitted

- **WHEN** any report event is emitted
- **THEN** the report names itself as the instance-pipeline report at version two and the collector accepts
  the event

### Requirement: The report covers a single-environment run only

The pipeline SHALL produce the report for a single-environment run, and SHALL produce no report and emit
no report events for a multi-environment fan-out run.

#### Scenario: A multi-environment run

- **WHEN** the pipeline runs over several environments in one run
- **THEN** the pipeline produces no report and emits no report events

### Requirement: Reporting is gated by the collector toggle

The pipeline SHALL emit report events only when the Metrics Collector is enabled, and SHALL emit nothing
when it is not.

#### Scenario: The collector is not enabled

- **WHEN** the Metrics Collector is not enabled for the run
- **THEN** the pipeline emits no report events

### Requirement: The report carries the CI attributes the template declares

The report SHALL carry, in a `ciAttributes` object, every non-empty pipeline variable the template declares
with the `METRICS_ATTR_` prefix, as the key left after the prefix is stripped and the value the runner
delivered, and SHALL omit the object when the template declares none. The pipeline SHALL read the declarations
at the start of the run and carry the object in every event of the run, including the sync job.

#### Scenario: The template declares CI attributes

- **WHEN** the template sets `METRICS_ATTR_CI_RUNNER` to the runner and the run emits an event
- **THEN** the report carries `ciAttributes` with key `CI_RUNNER` and the value the runner delivered

#### Scenario: The template declares nothing

- **WHEN** the template sets no `METRICS_ATTR_` variable and the run emits an event
- **THEN** the report carries no `ciAttributes` object

#### Scenario: A declared variable names a value this GitLab version does not set

- **WHEN** the template declares `METRICS_ATTR_X` bound to a CI variable this GitLab version leaves empty
- **THEN** the report omits key `X` and still carries the other declared keys, and the declaration is safe to keep

#### Scenario: A declaration is not a valid attribute name

- **WHEN** a declared name, after the prefix is stripped, is empty, longer than 64 characters, or holds a
  character outside letters, digits, and underscores
- **THEN** the report omits that key, keeps the other declared keys, and the job log names the rejected variable

#### Scenario: The sync job reports

- **WHEN** the sync job emits an event for a run whose env-prepare captured CI attributes
- **THEN** the sync event carries the same `ciAttributes` env-prepare captured, whatever the sync job declares
