# Altus HR Assistant: Local AI Agent

A locally running agent that turns plain-English HR requests into verified steps, runs them on an
employee dataset and returns results. No third-party AI API is used. Inference runs on the CPU.

## Features
- Attendance analysis by threshold, department and month, with CSV and Markdown reports
- Lowest and highest attendance, sharp drops and repeat low attendance
- Editable warning letters, recorded in the app (no email is delivered by the server)
- Leave applications with approve and deny
- Recognition list and printable certificate
- Task history

## Architecture
    Next.js (3000) -> FastAPI (8000) -> HR rule router, else trained transformer planner
                                        -> guardrail (model plans) -> human approval
                                        -> pandas tools -> reports and SQLite

## Project files
| Path | Content |
|---|---|
| backend/app/ | API, agent, model, guardrail, tools |
| backend/train.py, evaluate.py | Training and evaluation |
| backend/make_data.py, seed_hr.py | Synthetic data generators |
| backend/data/ | Training, validation, test and employee data |
| backend/model/ | Trained model planner.pt, training log, evaluation results |
| backend/tests/ | Automated tests |
| frontend/ | Next.js user interface |
| run.sh | Starts backend and frontend |

## Setup (Ubuntu)
Needs internet for installation only, Python 3.12 and Node 20.9 or newer.

### 1. System tools
    sudo apt update && sudo apt install -y git curl
    curl -LsSf https://astral.sh/uv/install.sh | sh
    source $HOME/.local/bin/env
    curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
    source ~/.nvm/nvm.sh && nvm install 22

### 2. Get the code
    git clone https://github.com/Mayank-art-coder/altus-agent.git
    cd altus-agent

### 3. Backend
    cd backend
    uv venv -p 3.12 .venv
    source .venv/bin/activate
    uv pip install torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu
    uv pip install -r requirements.txt

### 4. Frontend
    cd ../frontend
    npm ci

### 5. Run
    cd ..
    bash run.sh

Open http://localhost:3000. API documentation: http://127.0.0.1:8000/docs. Stop with Ctrl+C.
The trained model and data are included, so no training is needed to run.

## Retrain and test (optional, from backend/ with .venv active)
    python train.py        # 12 epochs, overwrites model/planner.pt
    python evaluate.py     # untrained versus trained
    python -m pytest -q

If you run make_data.py (it regenerates all data), run seed_hr.py afterwards.

## Model
- Small transformer encoder (2 layers, 4 heads, width 128, 291,345 parameters), trained from scratch
- Five heads: intent, comparison, sort, limit, department summary
- 4,000 training and 300 validation sentences from templates; AdamW, one-cycle, batch 64, 12 epochs
- 12 hand-written test sentences: 9/12 model alone, 10/12 with guardrail
- Validation accuracy near 100% overstates real use, as it shares templates with training
- HR features (leave, trends, warnings, recognition, lowest/highest) use keyword rules, not the model

## Try these
- Identify employees whose attendance is below 80% and generate a summary report
- Find employees in Sales who has lowest attendance in September
- Draft warning notices for low attendance in November
- Check leave details for E002
- Delete the attendance records (refused)

## API
| Method | Path |
|---|---|
| POST | /api/agent/chat, /api/agent/execute |
| GET | /api/agent/status, /api/agent/history, /api/agent/report/{id}.csv or .md |
| GET, POST | /api/agent/leaves, /api/agent/notices |
| POST | /api/agent/leaves/{id} |
| GET | /api/agent/draft |

## Limitations
- No login or authentication: use only the included synthetic data
- English only; data covers September to November 2026
- Approved leave is omitted from a letter's absent dates but still counts against the percentage

## Demo
Video link: ADD_LINK_HERE
