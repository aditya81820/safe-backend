from pydantic import BaseModel
from typing import Dict

class ModelConfig(BaseModel):
    enabled: bool

class TaskConfig(BaseModel):
    enabled: bool
    models: Dict[str, ModelConfig]

class TaskModelMappingResponse(BaseModel):
    mappings: Dict[str, TaskConfig]