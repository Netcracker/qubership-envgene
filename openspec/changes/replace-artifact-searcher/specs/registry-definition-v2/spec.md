# Spec Delta

## Purpose

Defines the Registry Definition v2 fields that let EnvGene build a download provider for an artifact's registry,
including the AWS and GCP repository fields this change adds so the cloud provider can be built from the RegDef rather
than derived from the registry URL.

## ADDED Requirements

### Requirement: RegDef v2 carries the AWS repository

A RegDef v2 whose Maven provider is AWS SHALL carry the CodeArtifact repository alongside the domain and region, so
EnvGene can build the AWS provider from the RegDef fields.

#### Scenario: An AWS RegDef v2 names its repository

- **WHEN** EnvGene reads a RegDef v2 whose provider is `aws` and that sets the AWS domain, region, and repository
- **THEN** the RegDef validates and exposes those three values so the AWS provider is built from them

#### Scenario: An AWS RegDef v2 omits the repository

- **WHEN** EnvGene reads a RegDef v2 whose provider is `aws` but that omits the AWS repository
- **THEN** EnvGene reports the RegDef as invalid for artifact resolution with a message naming the missing repository,
  and does not attempt a download with an incomplete AWS provider

### Requirement: RegDef v2 carries the GCP project, region, and repository

A RegDef v2 whose Maven provider is GCP SHALL carry the Artifact Registry project, region, and repository, so EnvGene can
build the GCP provider from the RegDef fields.

#### Scenario: A GCP RegDef v2 names its coordinates

- **WHEN** EnvGene reads a RegDef v2 whose provider is `gcp` and that sets the GCP project, region, and repository
- **THEN** the RegDef validates and exposes those values so the GCP provider is built from them

#### Scenario: A GCP RegDef v2 omits the repository

- **WHEN** EnvGene reads a RegDef v2 whose provider is `gcp` but that omits the GCP repository
- **THEN** EnvGene reports the RegDef as invalid for artifact resolution with a message naming the missing repository,
  and does not attempt a download with an incomplete GCP provider
