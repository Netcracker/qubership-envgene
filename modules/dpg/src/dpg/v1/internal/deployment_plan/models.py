from typing import Dict, List, Literal, Union
from pydantic import BaseModel, Field
from enum import StrEnum, unique

import uuid
import uuid6


@unique
class GenerationType(StrEnum):
    UNIQ_FOR_APP = "UniqForApp"
    UNIQ_FOR_VERSION = "UniqForVersion"
    UNIQ_FOR_RUN = "UniqForRun"


class DeployPlanEntity(BaseModel):
    wave: int = 0
    version: str
    deploy_postfix: str = Field(alias='deployPostfix', default='')
    namespace: str = Field(default="")
    generation_type: GenerationType = Field(alias='generationType', default=GenerationType.UNIQ_FOR_APP)
    generation_id: Union[uuid.UUID, Literal[""]] = Field(alias='generationId', default="")

    @property
    def app_name(self) -> str:
        return self.version.split(":")[0]

    @property
    def _id(self) -> str:
        name, version = self.version.split(":")
        id = f"{name}/{self.namespace}"
        if self.generation_type == GenerationType.UNIQ_FOR_VERSION:
            id += "/" + version
        if self.generation_type == GenerationType.UNIQ_FOR_RUN:
            id += "/" + str(self.generation_id)
        return id

    def __eq__(self, other: "DeployPlanEntity") -> bool:
        return self._id == other._id

    def __repr__(self):
        return f"DeployPlanEntity(wave={self.wave}, version='{self.version}', namespace='{self.namespace}', deploy_postfix='{self.deploy_postfix}')"


class DeployPlan(BaseModel):
    entities: List[DeployPlanEntity] = Field(default_factory=list)

    @classmethod
    def from_dict(cls, v: list) -> 'DeployPlan':
        return cls(entities=[DeployPlanEntity.model_validate(item) for item in v])

    def to_dict(self) -> list:
        return [entity.model_dump(mode="json", by_alias=True) for entity in self.entities]

    def validate_namespaces(self):
        for entity in self.entities:
            if entity.namespace == "":
                raise ValueError(f"Namespace is not defined for entity={entity}")

    def __str__(self):
        by_wave: Dict[int, List[DeployPlanEntity]] = {}
        for entity in self.entities:
            by_wave.setdefault(entity.wave, []).append(entity)
        output = ""
        for wave in sorted(by_wave):
            output += f"- Wave #{wave}\n"
            for entity in by_wave[wave]:
                output += f"     - {entity}\n"
        return output
