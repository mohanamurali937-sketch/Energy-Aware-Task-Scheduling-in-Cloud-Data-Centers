import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import time

API_BASE = "http://127.0.0.1:8000"

st.set_page_config(
    page_title="GridQueue | Deadline- & Resource-Aware Job Scheduler",
    page_icon="⚡",
    layout="wide",
)

st.title("⚡ GridQueue: Deadline- & Resource-Aware Batch Job Scheduler")
st.caption("Connected Full-Stack Prototype (FastAPI Backend + SQLite Telemetry + Streamlit Dashboard)")


def api_get(path):
    try:
        r = requests.get(f"{API_BASE}{path}", timeout=3)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        st.error(f"Backend connection error ({path}): {e}. Start FastAPI server first using `uvicorn backend.main:app --reload`.")
        return None


def api_post(path, json_data=None, params=None):
    try:
        r = requests.post(f"{API_BASE}{path}", json=json_data, params=params, timeout=3)
        if r.status_code >= 400:
            st.warning(r.json().get("detail", "Request error"))
            return None
        return r.json()
    except Exception as e:
        st.error(f"Backend connection error ({path}): {e}")
        return None


# Sidebar: Cluster & Policy Controls
with st.sidebar:
    st.header("⚙️ Cluster & Policy Settings")
    state_init = api_get("/api/state")
    if state_init:
        cur_cfg = state_init["config"]
        policy = st.selectbox(
            "Scheduling Policy",
            ["GRIDQUEUE", "FIFO", "STATIC_PRIORITY"],
            index=["GRIDQUEUE", "FIFO", "STATIC_PRIORITY"].index(cur_cfg["policy"]),
            help="Compare GridQueue's dynamic deadline-slack & resource-fit scheduler against FIFO and Static Priority baselines.",
        )
        total_cpu = st.slider("Total Cluster CPU Cores", 4, 64, cur_cfg["total_cpu_cores"], step=2)
        total_mem = st.slider("Total Cluster Memory (GB)", 8.0, 128.0, float(cur_cfg["total_memory_gb"]), step=4.0)
        preempt = st.checkbox("Enable Controlled Preemption (GridQueue)", value=cur_cfg["enable_preemption"])

        if st.button("Apply Cluster Config", use_container_width=True):
            api_post("/api/config", {
                "total_cpu_cores": total_cpu,
                "total_memory_gb": total_mem,
                "policy": policy,
                "enable_preemption": preempt,
            })
            st.success("Policy & cluster updated!")
            st.rerun()

    st.divider()
    st.header("🕹️ Simulation Controls")
    col_s1, col_s2 = st.columns(2)
    with col_s1:
        if st.button("▶ Step +1s", use_container_width=True):
            api_post("/api/step", params={"ticks": 1})
            st.rerun()
    with col_s2:
        if st.button("⏩ Step +5s", use_container_width=True):
            api_post("/api/step", params={"ticks": 5})
            st.rerun()

    if st.button("📦 Load Mixed Burst Workload (6 Jobs)", use_container_width=True):
        api_post("/api/jobs/seed")
        st.rerun()

    if st.button("🔄 Reset Cluster & Logs", use_container_width=True):
        api_post("/api/reset")
        st.rerun()

    auto_run = st.toggle("Auto-Advance Simulation (1s tick)")

# Fetch latest state
state = api_get("/api/state")
if not state:
    st.stop()

metrics = state["metrics"]
jobs = state["jobs"]
telemetry = state["telemetry"]
util_hist = state["utilization_history"]

# KPI Metrics Row
k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Sim Time", f"{metrics['sim_time']}s")
k2.metric("Active Policy", metrics["policy"])
k3.metric("Deadline Hit Rate", f"{metrics['deadline_hit_rate_pct']}%", f"Missed: {metrics['missed_deadlines']}")
k4.metric("CPU Utilization", f"{metrics['cpu_util_pct']}%")
k5.metric("Memory Utilization", f"{metrics['mem_util_pct']}%")
k6.metric("Avg Wait / Preemptions", f"{metrics['avg_wait_sec']}s", f"Preempts: {metrics['total_preemptions']}")

st.divider()

# Submit New Job Form + Utilization Chart
left_col, right_col = st.columns([1, 1.5])

with left_col:
    st.subheader("➕ Submit Batch Job")
    with st.form("submit_job_form", clear_on_submit=True):
        name = st.text_input("Job Name", value="Model_Eval_Task")
        workload_type = st.selectbox("Workload Type", ["ML_TRAINING", "INFERENCE", "DATA_PIPELINE", "SIMULATION", "RENDER"])
        c1, c2 = st.columns(2)
        cpu_cores = c1.number_input("CPU Cores", min_value=1, max_value=32, value=4)
        memory_gb = c2.number_input("Memory (GB)", min_value=0.5, max_value=128.0, value=6.0, step=0.5)
        c3, c4 = st.columns(2)
        duration_sec = c3.number_input("Execution Duration (s)", min_value=1, max_value=300, value=10)
        deadline_sec = c4.number_input("Relative Deadline (s)", min_value=1, max_value=600, value=18)
        base_priority = st.slider("Base Priority (1-10)", 1, 10, 6)
        submitted = st.form_submit_button("Enqueue Job", use_container_width=True)
        if submitted:
            res = api_post("/api/jobs", {
                "name": name,
                "workload_type": workload_type,
                "cpu_cores": int(cpu_cores),
                "memory_gb": float(memory_gb),
                "duration_sec": int(duration_sec),
                "deadline_sec": int(deadline_sec),
                "base_priority": int(base_priority),
            })
            if res:
                st.success(f"Enqueued '{name}'")
                st.rerun()

with right_col:
    st.subheader("📈 Real-Time Cluster Resource Utilization")
    if util_hist:
        df_util = pd.DataFrame(util_hist)
        fig = px.line(
            df_util,
            x="sim_time",
            y=["cpu_util_pct", "mem_util_pct"],
            labels={"sim_time": "Simulation Time (s)", "value": "Utilization (%)", "variable": "Metric"},
        )
        fig.update_layout(height=320, margin=dict(l=20, r=20, t=20, b=20))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Step the simulation or load a burst workload to view live resource utilization curves.")

# Active & Completed Jobs Table
st.subheader("📋 Job Queue & Execution State")
if jobs:
    df_jobs = pd.DataFrame(jobs)[[
        "id", "name", "workload_type", "status", "cpu_cores", "memory_gb",
        "remaining_sec", "duration_sec", "deadline_sec", "urgency_score",
        "preemptions", "decision_reason"
    ]]
    st.dataframe(df_jobs, use_container_width=True, hide_index=True)
else:
    st.info("No jobs in the cluster yet. Submit a job or click 'Load Mixed Burst Workload' in the sidebar.")

# Telemetry & SQLite Historical Benchmark Comparison
t_col1, t_col2 = st.columns(2)
with t_col1:
    st.subheader("🧾 Live Scheduler Decision Telemetry")
    if telemetry:
        df_tel = pd.DataFrame(telemetry)[["sim_time", "job_name", "action", "reason"]]
        st.dataframe(df_tel, use_container_width=True, hide_index=True, height=260)
    else:
        st.caption("No telemetry events recorded yet.")

with t_col2:
    st.subheader("📊 Historical Policy Benchmark (SQLite)")
    hist = api_get("/api/history")
    if hist and hist.get("history"):
        df_hist = pd.DataFrame(hist["history"])
        summary = df_hist.groupby("policy").agg(
            jobs=("id", "count"),
            hit_rate_pct=("met_deadline", lambda s: round(s.mean() * 100, 1)),
            avg_turnaround=("turnaround_sec", lambda s: round(s.mean(), 2)),
            avg_wait=("wait_sec", lambda s: round(s.mean(), 2)),
        ).reset_index()
        st.dataframe(summary, use_container_width=True, hide_index=True)
        st.caption("Tip: Run the same burst workload under FIFO, STATIC_PRIORITY, and GRIDQUEUE to compare deadline hit rates side-by-side.")
    else:
        st.caption("Complete jobs to populate cross-policy comparison metrics.")

if auto_run:
    time.sleep(1.0)
    api_post("/api/step", params={"ticks": 1})
    st.rerun()
