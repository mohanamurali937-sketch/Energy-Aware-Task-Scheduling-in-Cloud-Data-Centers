import sqlite3
import json
from typing import List, Dict, Any

DB_PATH = "gridqueue_telemetry.db"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS completed_jobs (
            id TEXT PRIMARY KEY,
            name TEXT,
            workload_type TEXT,
            policy TEXT,
            cpu_cores INTEGER,
            memory_gb REAL,
            duration_sec INTEGER,
            deadline_sec INTEGER,
            turnaround_sec REAL,
            wait_sec REAL,
            preemptions INTEGER,
            met_deadline INTEGER,
            decision_reason TEXT
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS telemetry_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sim_time INTEGER,
            job_id TEXT,
            job_name TEXT,
            action TEXT,
            reason TEXT,
            cpu_util_pct REAL,
            mem_util_pct REAL
        )
    ''')
    conn.commit()
    conn.close()


def save_completed_job(record: Dict[str, Any]):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('''
        INSERT OR REPLACE INTO completed_jobs
        (id, name, workload_type, policy, cpu_cores, memory_gb, duration_sec,
         deadline_sec, turnaround_sec, wait_sec, preemptions, met_deadline, decision_reason)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        record["id"], record["name"], record["workload_type"], record["policy"],
        record["cpu_cores"], record["memory_gb"], record["duration_sec"],
        record["deadline_sec"], record["turnaround_sec"], record["wait_sec"],
        record["preemptions"], int(record["met_deadline"]), record["decision_reason"]
    ))
    conn.commit()
    conn.close()


def log_telemetry(sim_time: int, job_id: str, job_name: str, action: str, reason: str, cpu_util: float, mem_util: float):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('''
        INSERT INTO telemetry_logs (sim_time, job_id, job_name, action, reason, cpu_util_pct, mem_util_pct)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (sim_time, job_id, job_name, action, reason, cpu_util, mem_util))
    conn.commit()
    conn.close()


def fetch_history() -> List[Dict[str, Any]]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("SELECT * FROM completed_jobs ORDER BY rowid DESC LIMIT 100")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def clear_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DELETE FROM completed_jobs")
    cur.execute("DELETE FROM telemetry_logs")
    conn.commit()
    conn.close()
