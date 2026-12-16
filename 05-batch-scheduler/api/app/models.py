from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum

class JobState(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"

class JobSubmitRequest(BaseModel):
    job_name: str = Field(..., example="my_training_job")
    script: str = Field(..., example="#!/bin/bash\necho Hello from Slurm\nsleep 30")
    partition: str = "debug"
    cpus: int = Field(1, ge=1, le=64)
    memory_mb: int = Field(1024, ge=128)
    gpus: int = Field(0, ge=0, le=8)
    time_limit: str = Field("00:30:00", example="01:00:00")

class JobSubmitResponse(BaseModel):
    job_id: str
    slurm_job_id: Optional[str] = None
    message: Optional[str] = None

class JobStatusResponse(BaseModel):
    job_id: str
    slurm_job_id: Optional[str] = None
    state: JobState
    runtime: Optional[str] = None
    node: Optional[str] = None
    raw: Optional[str] = None