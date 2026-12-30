"""EnvGene enums: operation, pipeline and strategy types."""

from enum import Enum


class CaseInsensitiveEnum(str, Enum):

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            value = value.upper()

            for member in cls:
                if member.value == value:
                    return member

        return None


class TemplateVersionUpdateMode(CaseInsensitiveEnum):
    PERSISTENT = "PERSISTENT"
    TEMPORARY = "TEMPORARY"


class OperationType(CaseInsensitiveEnum):
    DEPLOY = "DEPLOY"
    CLEAN = "CLEAN"
    BGD = "BGD"

    @classmethod
    def _missing_(cls, value):
        if not value:
            return cls.DEPLOY

        return super()._missing_(value)


class BgdOperation(CaseInsensitiveEnum):
    WARMUP = "WARMUP"
    COMMIT = "COMMIT"
    PROMOTE = "PROMOTE"
    ROLLBACK = "ROLLBACK"
    INIT_DOMAIN = "INIT-DOMAIN"


class DeltaDeployType(CaseInsensitiveEnum):
    NONE = "NONE"
    DIFF_AND_HEAL = "DIFF_AND_HEAL"
    DIFF = "DIFF"


class PipelineType(CaseInsensitiveEnum):
    LEGACY = "LEGACY"
    GITLAB_DEPLOY = "GITLAB_DEPLOY"


class SaveArtifactsStrategy(CaseInsensitiveEnum):
    ALWAYS = "ALWAYS"
    NEVER = "NEVER"


class ArtifactCoordinateSource(CaseInsensitiveEnum):
    AUTO = "AUTO"
    REGDEF = "REGDEF"


class ExternalCredentialProvisioning(CaseInsensitiveEnum):
    APPLY = "APPLY"
    SKIP = "SKIP"


class CredentialMode(CaseInsensitiveEnum):
    LOCAL = "LOCAL"
    EXTERNAL = "EXTERNAL"


class AppRegDefsPlacement(CaseInsensitiveEnum):
    ROOT = "ROOT"
    ENV = "ENV"
    DUAL = "DUAL"

    @classmethod
    def parse(cls, value: "str | AppRegDefsPlacement") -> "AppRegDefsPlacement":
        try:
            return cls(value)
        except ValueError:
            allowed = ", ".join(repr(m.value.lower()) for m in cls)
            raise ValueError(
                f"Unknown 'app_reg_defs_placement' value: {value!r}. Expected one of: {allowed}") from None

    @property
    def writes_root(self) -> bool:
        return self is not AppRegDefsPlacement.ENV

    @property
    def writes_env(self) -> bool:
        return self is not AppRegDefsPlacement.ROOT
