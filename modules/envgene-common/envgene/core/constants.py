"""EnvGene constants without logic: cleanup targets and size limits."""

cleanup_targets = [
    "Applications",
    "Namespaces",
    "Profiles",
    "cloud.yml",
    "tenant.yml",
    "bg_domain.yml",
    "composite_structure.yml",
]

CI_JOB_ARTIFACT_MAX_SIZE_MB = 300
SBOM_RETENTION_MAX_SIZE_MB = 200
