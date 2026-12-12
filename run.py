import subprocess
import sys
import time


def main():
    print("Starting GridQueue FastAPI Backend on http://127.0.0.1:8000 ...")
    backend_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000"]
    )
    time.sleep(2)

    print("Starting GridQueue Streamlit Frontend on http://localhost:8501 ...")
    frontend_proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "frontend/app.py"]
    )

    try:
        backend_proc.wait()
        frontend_proc.wait()
    except KeyboardInterrupt:
        print("\nShutting down GridQueue...")
        backend_proc.terminate()
        frontend_proc.terminate()


if __name__ == "__main__":
    main()
