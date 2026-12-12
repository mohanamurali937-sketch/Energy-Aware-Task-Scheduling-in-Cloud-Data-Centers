from typing import List, Dict, Any
import random
from .models import Job, JobCreate, JobStatus, SchedulingPolicy, ClusterConfig, TelemetryEvent
from .database import init_db, save_completed_job, log_telemetry, clear_db


class GridQueueScheduler:
    """
    Core scheduling engine supporting:
    1. GRIDQUEUE: Dynamic Deadline-Slack + Resource-Fit + Contention-Aware Preemption
    2. FIFO: Standard First-In First-Out baseline
    3. STATIC_PRIORITY: Fixed priority baseline
    """

    def __init__(self):
        init_db()
        self.config = ClusterConfig()
        self.sim_time: int = 0
        self.jobs: Dict[str, Job] = {}
        self.telemetry: List[TelemetryEvent] = []
        self.utilization_history: List[Dict[str, Any]] = []

    def reset(self):
        self.sim_time = 0
        self.jobs.clear()
        self.telemetry.clear()
        self.utilization_history.clear()
        clear_db()

    def update_config(self, cfg: ClusterConfig):
        self.config = cfg

    def submit_job(self, payload: JobCreate) -> Job:
        job = Job(
            name=payload.name,
            workload_type=payload.workload_type,
            cpu_cores=payload.cpu_cores,
            memory_gb=payload.memory_gb,
            duration_sec=payload.duration_sec,
            remaining_sec=payload.duration_sec,
            deadline_sec=payload.deadline_sec,
            base_priority=payload.base_priority,
            submitted_at=float(self.sim_time),
        )
        job.urgency_score = self._compute_urgency(job)
        self.jobs[job.id] = job
        self._record_event(job, "SUBMITTED", f"Queued with urgency={job.urgency_score:.2f}")
        return job

    def seed_burst_workload(self) -> List[Job]:
        samples = [
            JobCreate(name="Nightly_ETL_Batch", workload_type="DATA_PIPELINE", cpu_cores=8, memory_gb=16.0, duration_sec=25, deadline_sec=90, base_priority=4),
            JobCreate(name="Urgent_Fraud_Inference", workload_type="INFERENCE", cpu_cores=2, memory_gb=4.0, duration_sec=6, deadline_sec=10, base_priority=6),
            JobCreate(name="CNN_Hyperparam_Sweep", workload_type="ML_TRAINING", cpu_cores=6, memory_gb=12.0, duration_sec=18, deadline_sec=35, base_priority=7),
            JobCreate(name="PDF_Report_Render", workload_type="RENDER", cpu_cores=2, memory_gb=2.0, duration_sec=4, deadline_sec=8, base_priority=5),
            JobCreate(name="Genomics_Alignment", workload_type="SIMULATION", cpu_cores=8, memory_gb=14.0, duration_sec=20, deadline_sec=30, base_priority=8),
            JobCreate(name="Log_Index_Compaction", workload_type="MAINTENANCE", cpu_cores=4, memory_gb=6.0, duration_sec=12, deadline_sec=60, base_priority=3),
        ]
        created = []
        for s in samples:
            created.append(self.submit_job(s))
        return created

    def _used_resources(self):
        running = [j for j in self.jobs.values() if j.status == JobStatus.RUNNING]
        used_cpu = sum(j.cpu_cores for j in running)
        used_mem = sum(j.memory_gb for j in running)
        return used_cpu, used_mem

    def _compute_urgency(self, job: Job) -> float:
        if self.config.policy == SchedulingPolicy.FIFO:
            return -job.submitted_at
        if self.config.policy == SchedulingPolicy.STATIC_PRIORITY:
            return float(job.base_priority)

        # GRIDQUEUE composite score:
        # 1. Slack time = (submitted_at + deadline_sec) - sim_time - remaining_sec
        elapsed = self.sim_time - job.submitted_at
        time_left_to_deadline = max(1.0, float(job.deadline_sec - elapsed))
        slack = time_left_to_deadline - job.remaining_sec

        # Smaller or negative slack -> much higher urgency
        slack_factor = 100.0 / max(1.0, slack + 5.0)

        # 2. Resource fit bonus (favors compact jobs when cluster is congested)
        used_cpu, used_mem = self._used_resources()
        cpu_pressure = used_cpu / max(1, self.config.total_cpu_cores)
        resource_share = (job.cpu_cores / self.config.total_cpu_cores) + (job.memory_gb / self.config.total_memory_gb)
        fit_bonus = (1.0 - min(1.0, resource_share / 2.0)) * (15.0 * (1.0 + cpu_pressure))

        # 3. Base priority weight
        priority_term = job.base_priority * 2.5

        return round(slack_factor + fit_bonus + priority_term, 3)

    def _record_event(self, job: Job, action: str, reason: str):
        used_cpu, used_mem = self._used_resources()
        cpu_pct = round((used_cpu / self.config.total_cpu_cores) * 100, 1)
        mem_pct = round((used_mem / self.config.total_memory_gb) * 100, 1)
        job.decision_reason = reason
        evt = TelemetryEvent(
            timestamp=float(self.sim_time),
            sim_time=self.sim_time,
            job_id=job.id,
            job_name=job.name,
            action=action,
            reason=reason,
            cpu_util_pct=cpu_pct,
            mem_util_pct=mem_pct,
        )
        self.telemetry.append(evt)
        if len(self.telemetry) > 200:
            self.telemetry = self.telemetry[-200:]
        log_telemetry(self.sim_time, job.id, job.name, action, reason, cpu_pct, mem_pct)

    def step(self, ticks: int = 1) -> Dict[str, Any]:
        for _ in range(ticks):
            self.sim_time += 1

            # 1. Advance running jobs
            for job in list(self.jobs.values()):
                if job.status == JobStatus.RUNNING:
                    job.remaining_sec -= 1
                    if job.remaining_sec <= 0:
                        job.remaining_sec = 0
                        job.completed_at = float(self.sim_time)
                        turnaround = job.completed_at - job.submitted_at
                        met = turnaround <= job.deadline_sec
                        job.status = JobStatus.COMPLETED if met else JobStatus.MISSED_DEADLINE
                        wait_time = max(0.0, turnaround - job.duration_sec)
                        reason = f"Finished at t={self.sim_time}s (turnaround={turnaround:.0f}s vs deadline={job.deadline_sec}s)"
                        self._record_event(job, job.status.value, reason)
                        save_completed_job({
                            "id": job.id,
                            "name": job.name,
                            "workload_type": job.workload_type,
                            "policy": self.config.policy.value,
                            "cpu_cores": job.cpu_cores,
                            "memory_gb": job.memory_gb,
                            "duration_sec": job.duration_sec,
                            "deadline_sec": job.deadline_sec,
                            "turnaround_sec": turnaround,
                            "wait_sec": wait_time,
                            "preemptions": job.preemptions,
                            "met_deadline": met,
                            "decision_reason": reason,
                        })

            # 2. Recompute urgency for waiting/preempted/running jobs
            for job in self.jobs.values():
                if job.status in (JobStatus.QUEUED, JobStatus.PREEMPTED, JobStatus.RUNNING):
                    job.urgency_score = self._compute_urgency(job)

            # 3. Controlled preemption (GRIDQUEUE only)
            if self.config.policy == SchedulingPolicy.GRIDQUEUE and self.config.enable_preemption:
                waiting = sorted(
                    [j for j in self.jobs.values() if j.status in (JobStatus.QUEUED, JobStatus.PREEMPTED)],
                    key=lambda x: x.urgency_score,
                    reverse=True,
                )
                running = sorted(
                    [j for j in self.jobs.values() if j.status == JobStatus.RUNNING],
                    key=lambda x: x.urgency_score,
                )
                for w_job in waiting:
                    used_cpu, used_mem = self._used_resources()
                    free_cpu = self.config.total_cpu_cores - used_cpu
                    free_mem = self.config.total_memory_gb - used_mem
                    if w_job.cpu_cores <= free_cpu and w_job.memory_gb <= free_mem:
                        continue
                    # Check if preempting lowest-urgency running job frees enough room and is worthwhile
                    for r_job in running:
                        if w_job.urgency_score > r_job.urgency_score * 1.35 and r_job.preemptions < 2:
                            if (free_cpu + r_job.cpu_cores >= w_job.cpu_cores) and (free_mem + r_job.memory_gb >= w_job.memory_gb):
                                r_job.status = JobStatus.PREEMPTED
                                r_job.preemptions += 1
                                self._record_event(
                                    r_job,
                                    "PREEMPTED",
                                    f"Yielded resources to urgent job '{w_job.name}' (urgency {w_job.urgency_score:.1f} vs {r_job.urgency_score:.1f})",
                                )
                                break

            # 4. Dispatch waiting jobs based on active policy
            candidates = sorted(
                [j for j in self.jobs.values() if j.status in (JobStatus.QUEUED, JobStatus.PREEMPTED)],
                key=lambda x: x.urgency_score,
                reverse=True,
            )
            for job in candidates:
                used_cpu, used_mem = self._used_resources()
                free_cpu = self.config.total_cpu_cores - used_cpu
                free_mem = self.config.total_memory_gb - used_mem
                if job.cpu_cores <= free_cpu and job.memory_gb <= free_mem:
                    if job.started_at is None:
                        job.started_at = float(self.sim_time)
                    job.status = JobStatus.RUNNING
                    self._record_event(
                        job,
                        "DISPATCHED",
                        f"Scheduled via {self.config.policy.value} (score={job.urgency_score:.2f}, CPU={job.cpu_cores}, MEM={job.memory_gb}GB)",
                    )

            # 5. Record utilization snapshot
            used_cpu, used_mem = self._used_resources()
            self.utilization_history.append({
                "sim_time": self.sim_time,
                "cpu_util_pct": round((used_cpu / self.config.total_cpu_cores) * 100, 1),
                "mem_util_pct": round((used_mem / self.config.total_memory_gb) * 100, 1),
                "running_jobs": len([j for j in self.jobs.values() if j.status == JobStatus.RUNNING]),
                "queued_jobs": len([j for j in self.jobs.values() if j.status in (JobStatus.QUEUED, JobStatus.PREEMPTED)]),
            })
            if len(self.utilization_history) > 150:
                self.utilization_history = self.utilization_history[-150:]

        return self.get_state()

    def get_metrics(self) -> Dict[str, Any]:
        finished = [j for j in self.jobs.values() if j.status in (JobStatus.COMPLETED, JobStatus.MISSED_DEADLINE)]
        met = [j for j in finished if j.status == JobStatus.COMPLETED]
        hit_rate = round((len(met) / len(finished)) * 100, 1) if finished else 100.0
        avg_turnaround = round(
            sum((j.completed_at - j.submitted_at) for j in finished) / len(finished), 2
        ) if finished else 0.0
        avg_wait = round(
            sum(max(0.0, (j.completed_at - j.submitted_at) - j.duration_sec) for j in finished) / len(finished), 2
        ) if finished else 0.0
        used_cpu, used_mem = self._used_resources()
        return {
            "sim_time": self.sim_time,
            "policy": self.config.policy.value,
            "total_jobs": len(self.jobs),
            "running_jobs": len([j for j in self.jobs.values() if j.status == JobStatus.RUNNING]),
            "queued_jobs": len([j for j in self.jobs.values() if j.status in (JobStatus.QUEUED, JobStatus.PREEMPTED)]),
            "completed_jobs": len(met),
            "missed_deadlines": len(finished) - len(met),
            "deadline_hit_rate_pct": hit_rate,
            "avg_turnaround_sec": avg_turnaround,
            "avg_wait_sec": avg_wait,
            "cpu_util_pct": round((used_cpu / self.config.total_cpu_cores) * 100, 1),
            "mem_util_pct": round((used_mem / self.config.total_memory_gb) * 100, 1),
            "total_preemptions": sum(j.preemptions for j in self.jobs.values()),
        }

    def get_state(self) -> Dict[str, Any]:
        return {
            "config": self.config.model_dump(),
            "metrics": self.get_metrics(),
            "jobs": [j.model_dump() for j in self.jobs.values()],
            "telemetry": [t.model_dump() for t in reversed(self.telemetry[-30:])],
            "utilization_history": self.utilization_history,
        }
