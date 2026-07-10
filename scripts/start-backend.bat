@echo off
REM Start the People Counter backend (FastAPI + YOLO)
cd /d "%~dp0backend"

if not exist ".venv\Scripts\activate.bat" (
    echo Creating virtual environment...
    python -m venv .venv
    call .venv\Scripts\activate.bat
    pip install -r requirements.txt
) else (
    call .venv\Scripts\activate.bat
)

echo Starting backend on http://localhost:8000
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
