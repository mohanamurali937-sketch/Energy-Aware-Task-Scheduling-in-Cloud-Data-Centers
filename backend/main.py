from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .models import JobCreate, ClusterConfig
from .scheduler import GridQueueScheduler
from .database import fetch_history

app = FastAPI(
    title="GridQueue Scheduler API",
    description="Deadline- & Resource-Aware Batch Job Scheduler with Preemption & Telemetry",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

scheduler = GridQueueScheduler()


@app.get("/")
def root():
    return {"service": "GridQueue Backend", "status": "online", "sim_time": scheduler.sim_time}


@app.get("/api/state")
def get_state():
    return scheduler.get_state()


@app.post("/api/config")
def set_config(cfg: ClusterConfig):
    scheduler.update_config(cfg)
    return {"message": "Configuration updated", "config": scheduler.config.model_dump()}


@app.post("/api/jobs")
def submit_job(payload: JobCreate):
    if payload.cpu_cores > scheduler.config.total_cpu_cores or payload.memory_gb > scheduler.config.total_memory_gb:
        raise HTTPException(
            status_code=400,
            detail="Job resource requirements exceed total cluster capacity.",
        )
    job = scheduler.submit_job(payload)
    return {"message": "Job submitted", "job": job.model_dump()}


@app.post("/api/jobs/seed")
def seed_jobs():
    jobs = scheduler.seed_burst_workload()
    return {"message": f"Seeded {len(jobs)} burst workload jobs", "count": len(jobs)}


@app.post("/api/step")
def step_simulation(ticks: int = 1):
    if ticks < 1 or ticks > 100:
        raise HTTPException(status_code=400, detail="ticks must be between 1 and 100")
    return scheduler.step(ticks=ticks)


@app.post("/api/reset")
def reset_simulation():
    scheduler.reset()
    return {"message": "Simulation reset", "state": scheduler.get_state()}


@app.get("/api/history")
def get_history():
    return {"history": fetch_history()}
