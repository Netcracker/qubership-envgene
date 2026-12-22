"""Models of the EnvGene config (configuration/config.yml)."""
from typing import Optional

from pydantic import (
    BaseModel, Field,
)



class SbomRetentionConfig(BaseModel):
    enabled: bool = Field(default=False)
    keep_versions_per_app: Optional[int] = Field(default=None, ge=0)
