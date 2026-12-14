# LifePilot AI – Adaptive AI Life Manager

LifePilot AI is a full-stack adaptive life and schedule management platform designed to help students, employees, and freelancers plan tasks, detect scheduling conflicts, recover from delays, and simulate schedule changes safely.

> **Current Stage:** Step 11 – Complete Responsive Frontend Dashboard UI connected to Auth, Tasks & Gemini Extraction, Adaptive Schedule, Recovery, What-If Simulator & Productivity Analytics.

---

## Tech Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, React Router
- **Backend:** Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL
- **AI (Upcoming Step):** Google Gemini API (backend-only)
- **Testing:** Pytest (Backend), Vitest (Frontend)

---

## Project Structure

```text
LifePilot-AI/
├── backend/                # FastAPI server, scheduling engine, AI adapter, DB migrations
├── frontend/               # React + TypeScript + Vite + Tailwind web application
├── .gitignore              # Root git ignore rules
└── README.md               # Setup and usage documentation
```

---

## Prerequisites (Windows)

- **Python 3.12+**
- **Node.js 20+ & npm**
- **PostgreSQL 15+** *(used in upcoming database steps)*

---

## Windows PowerShell Setup & Run Instructions

### 1. Backend Setup (FastAPI)

Open PowerShell in the project root (`LifePilot-AI`):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Start the FastAPI development server:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify the backend in your browser or PowerShell:
- Root endpoint: `http://127.0.0.1:8000/`
- Health endpoint: `http://127.0.0.1:8000/health`
- Interactive API docs: `http://127.0.0.1:8000/docs`

Run backend tests:

```powershell
pytest
```

---

### 2. Frontend Setup (React + Vite + Tailwind)

Open a **second** PowerShell terminal in the project root (`LifePilot-AI`):

```powershell
cd frontend
npm install
Copy-Item .env.example .env
```

Start the Vite development server:

```powershell
npm run dev
```

Open the frontend in your browser at:
- `http://localhost:5173/`

Build for production (type-check + bundle):

```powershell
npm run build
```

---

## Backend API Endpoints (`/api/v1`)

All endpoints except `/` and `/health` require `Authorization: Bearer <access_token>`.

### Authentication
- `POST /api/v1/auth/register` – Register a user with browser IANA timezone detection
- `POST /api/v1/auth/login` – Authenticate and obtain a short-lived JWT access token
- `GET /api/v1/auth/me` – Retrieve the authenticated user's profile

### Tasks & Natural-Language Extraction
- `POST /api/v1/tasks/extract` – Parse natural language via Gemini into an editable draft (zero DB writes)
- `POST /api/v1/tasks` – Save a confirmed task
- `GET /api/v1/tasks` – List the authenticated user's tasks (filterable by `status`, `priority`, `due_before`, `search`)
- `GET /api/v1/tasks/{task_id}` – Retrieve a single owned task
- `PATCH /api/v1/tasks/{task_id}` – Partially update an owned task
- `DELETE /api/v1/tasks/{task_id}` – Delete an unlogged owned task (`409` if `TaskLog` history exists)

### Deterministic Schedule & Approval-First Proposals
- `GET /api/v1/schedule/blocks` – List committed schedule blocks
- `POST /api/v1/schedule/blocks` – Create a fixed/locked block (`409` on overlap)
- `DELETE /api/v1/schedule/blocks/{block_id}` – Delete a planned block
- `GET /api/v1/schedule/conflicts` – Detect overlaps across active blocks
- `POST /api/v1/schedule/generate` – Generate a **`PENDING`** schedule proposal (`5`-minute default lead time)
- `GET /api/v1/proposals` – List user's proposals
- `GET /api/v1/proposals/{proposal_id}` – View a specific proposal
- `POST /api/v1/proposals/{proposal_id}/approve` – Re-validate and atomically apply `CREATE`/`MOVE`/`CANCEL` items
- `POST /api/v1/proposals/{proposal_id}/reject` – Reject a proposal without changing committed blocks

### Dynamic Schedule Recovery Engine
- `GET /api/v1/recovery/status` – View missed planned blocks, `DELAYED` tasks, and pending recovery proposals
- `POST /api/v1/recovery/delay` – Report extra/updated remaining task minutes, log delay, and create a `PENDING` recovery proposal
- `POST /api/v1/recovery/interruption` – Report an unexpected unavailable window and create a `PENDING` recovery proposal
- `POST /api/v1/recovery/analyze` – Detect missed planned blocks and delayed tasks and create a `PENDING` recovery proposal

### What-If Schedule Simulator
- `POST /api/v1/what-if/simulate` – Run an isolated in-memory schedule simulation with task overrides, hypothetical tasks, and temporary interruptions (zero database writes)

### Productivity Intelligence Engine
- `GET /api/v1/analytics/productivity` – Full timezone-aware, date-range-filterable analytics report (completion rates, planned vs. actual execution, delayed/overdue & frequently postponed tasks, daily/weekly trends, patterns, deterministic insights & recommendations, and explicit data limitations; strictly read-only)
- `GET /api/v1/analytics/overview` – Concise dashboard KPI summary derived from real user records (strictly read-only)
