from backend.scheduler import GridQueueScheduler
from backend.models import JobCreate, SchedulingPolicy, ClusterConfig


def test_gridqueue_prioritizes_urgent_deadline():
    sched = GridQueueScheduler()
    sched.reset()
    sched.update_config(ClusterConfig(total_cpu_cores=8, total_memory_gb=16.0, policy=SchedulingPolicy.GRIDQUEUE))

    # Long relaxed job submitted first
    j_long = sched.submit_job(JobCreate(
        name="Relaxed_Batch", cpu_cores=8, memory_gb=16.0, duration_sec=15, deadline_sec=100, base_priority=5
    ))
    # Urgent tight-deadline job submitted second
    j_urgent = sched.submit_job(JobCreate(
        name="Urgent_Task", cpu_cores=4, memory_gb=8.0, duration_sec=4, deadline_sec=6, base_priority=5
    ))

    sched.step(ticks=1)
    assert sched.jobs[j_urgent.id].status.value == "RUNNING"
    assert sched.jobs[j_long.id].status.value == "QUEUED"


def test_preemption_on_urgent_arrival():
    sched = GridQueueScheduler()
    sched.reset()
    sched.update_config(ClusterConfig(total_cpu_cores=8, total_memory_gb=16.0, policy=SchedulingPolicy.GRIDQUEUE, enable_preemption=True))

    j_bg = sched.submit_job(JobCreate(
        name="Background_ETL", cpu_cores=8, memory_gb=16.0, duration_sec=20, deadline_sec=120, base_priority=2
    ))
    sched.step(ticks=1)
    assert sched.jobs[j_bg.id].status.value == "RUNNING"

    # Now an urgent job arrives while cluster is 100% full
    j_crit = sched.submit_job(JobCreate(
        name="Critical_Inference", cpu_cores=4, memory_gb=8.0, duration_sec=3, deadline_sec=5, base_priority=9
    ))
    sched.step(ticks=1)
    assert sched.jobs[j_crit.id].status.value == "RUNNING"
    assert sched.jobs[j_bg.id].status.value == "PREEMPTED"
    assert sched.jobs[j_bg.id].preemptions == 1
