# GridQueue: Deadline- & Resource-Aware Batch Job Scheduler

A full-stack Python implementation of **GridQueue**, featuring a **FastAPI** scheduling backend, **SQLite** telemetry persistence, and an interactive **Streamlit** frontend dashboard.

## Project Structure
```text
GridQueue_Project/
├── backend/
│   ├── __init__.py
│   ├── database.py      # SQLite persistence for completed jobs & telemetry logs
│   ├── main.py          # FastAPI REST endpoints connecting frontend & scheduler
│   ├── models.py        # Pydantic data models & job lifecycle state definitions
│   └── scheduler.py     # GridQueue, FIFO, and Static Priority scheduling engines
├── frontend/
│   └── app.py           # Streamlit real-time dashboard & policy comparison UI
├── tests/
│   └── test_scheduler.py # Automated unit tests for slack scoring & preemption
├── requirements.txt
├── run.py               # One-command launcher for both backend and frontend
└── README.md
```

## How to Run Locally

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Launch both Backend & Frontend together:**
   ```bash
   python run.py
   ```
   - **Backend API & Swagger Docs:** `http://127.0.0.1:8000/docs`
   - **Frontend Dashboard:** `http://localhost:8501`

3. **(Optional) Run separately in two terminals:**
   - Terminal 1 (Backend): `uvicorn backend.main:app --reload`
   - Terminal 2 (Frontend): `streamlit run frontend/app.py`

4. **Run Unit Tests:**
   ```bash
   pytest
   ```
