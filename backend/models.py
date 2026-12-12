from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field
import time
import uuid


class JobStatus(str, Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    PREEMPTED = "PREEMPTED"
    COMPLETED = "COMPLETED"
    MISSED_DEADLINE = "MISSED_DEADLINE"


class SchedulingPolicy(str, Enum):
    GRIDQUEUE = "GRIDQUEUE"          # Dynamic Slack + Resource Fit + Contention Aware
    FIFO = "FIFO"                    # First-In First-Out Baseline
    STATIC_PRIORITY = "STATIC_PRIORITY"  # Fixed User Priority Baseline


class JobCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, example="ResNet50_Training")
    workload_type: str = Field(default="ML_TRAINING", example="ML_TRAINING")
    cpu_cores: int = Field(..., ge=1, le=32, example=4)
    memory_gb: float = Field(..., ge=0.5, le=128.0, example=8.0)
    duration_sec: int = Field(..., ge=1, le=3600, example=20)
    deadline_sec: int = Field(..., ge=1, le=7200, example=45)
    base_priority: int = Field(default=5, ge=1, le=10, example=7)


class Job(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str
    workload_type: str
    cpu_cores: int
    memory_gb: float
    duration_sec: int
    remaining_sec: int
    deadline_sec: int
    base_priority: int
    submitted_at: float = Field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    status: JobStatus = JobStatus.QUEUED
    preemptions: int = 0
    urgency_score: float = 0.0
    decision_reason: str = "Waiting in queue"


class ClusterConfig(BaseModel):
    total_cpu_cores: int = Field(default=16, ge=2, le=128)
    total_memory_gb: float = Field(default=32.0, ge=4.0, le=512.0)
    policy: SchedulingPolicy = SchedulingPolicy.GRIDQUEUE
    enable_preemption: bool = True


class TelemetryEvent(BaseModel):
    timestamp: float
    sim_time: int
    job_id: str
    job_name: str
    action: str
    reason: str
    cpu_util_pct: float
    mem_util_pct: float
