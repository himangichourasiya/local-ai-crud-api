# Local AI-Powered CRUD API (FastAPI + SQLAlchemy + Ollama + Systemd)

**Author:** Himangi Chourasiya (Python With AI Internship, Batch 4)

## Overview

A Python backend built with **FastAPI**, **SQLAlchemy ORM** (**SQLite**), and a local **Ollama** Llama model (`llama3.2:1b`, zero paid API keys required). It provides full Notes CRUD, local AI Q&A with optional note-grounded context, one-click note summarization, and is designed to run continuously as a Linux `systemd` background service with `journalctl` logging.

## Architecture

```text
Client / Swagger UI (/docs)
         │
         ▼
  FastAPI + Uvicorn  ──(Request Logging Middleware)──► journalctl
    ├── /notes/*     ──► SQLAlchemy ORM ──► SQLite (notes table)
    ├── /ai/ask      ──► Local Ollama (http://localhost:11434/api/generate)
    │                    + Optional note context injection
    │                    + Saves Q&A record to SQLite (qa_history table)
    └── /health      ──► Checks SQLite + Ollama availability
```

## Model Used & Why

- **Model:** `llama3.2:1b` (served locally via Ollama)
- **Why:** `llama3.2:1b` is a compact ~1.3 GB download that runs comfortably on standard laptop CPU/RAM with fast local inference latency and zero paid API keys. It handles short Q&A, note-grounded context answering, and 2-sentence note summarization reliably in a resource-constrained local/WSL environment.

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Service metadata and quick links (`/docs`, `/health`) |
| `GET` | `/health` | Checks SQLite and Ollama availability plus loaded models |
| `POST` | `/notes` | Create a new note (`title`, `content`, `tags`) |
| `GET` | `/notes` | List notes with optional `?search=`, `?tag=`, `?limit=`, `?offset=` |
| `GET` | `/notes/{note_id}` | Retrieve a single note by ID |
| `PUT` | `/notes/{note_id}` | Update a note's `title`, `content`, and/or `tags` |
| `DELETE` | `/notes/{note_id}` | Delete a note by ID |
| `POST` | `/notes/{note_id}/summarize` | Generate a 2-sentence summary of a note using Ollama |
| `POST` | `/ai/ask` | Ask the local LLM (with optional `use_notes_context: true`) and save to history |
| `GET` | `/ai/history` | List saved Q&A history with `?search=`, `?limit=`, `?offset=` |
| `GET` | `/ai/history/{qa_id}` | Retrieve a saved Q&A record by ID |
| `DELETE` | `/ai/history/{qa_id}` | Delete a saved Q&A record by ID |

## Setup & Run Instructions

### 1. Prerequisites
- Python 3.10+
- [Ollama](https://ollama.com/) installed and running locally

Pull the local model:
```bash
ollama pull llama3.2:1b
```

### 2. Local Development (`uvicorn`)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open interactive Swagger UI at **http://localhost:8000/docs**.

### 3. Running Tests
Tests mock Ollama so they run fast and offline:
```bash
pytest -v
# or without pytest:
python3 -m unittest discover -s tests -v
```

### 4. Linux `systemd` Deployment & Logs
Automated install:
```bash
chmod +x deploy/install_service.sh
./deploy/install_service.sh
```

Service management and log inspection:
```bash
# Check service status
sudo systemctl status ai-crud-api --no-pager

# View the last 30 log lines
journalctl -u ai-crud-api -n 30 --no-pager

# Follow live logs
journalctl -u ai-crud-api -f

# Restart after code or .env changes
sudo systemctl restart ai-crud-api
```

## Challenge Faced & Solution

- **Swagger `/ai/ask` HTTP `503` on Default Request Body:** During Swagger UI testing, `POST /ai/ask` initially returned HTTP `503` because Swagger pre-filled `"model": "string"` in the example JSON payload instead of an installed Ollama model. Passing `"model": "llama3.2:1b"` in the request body—and updating `OLLAMA_MODEL=llama3.2:1b` in `.env` and `.env.example`—resolved the issue immediately and verified that our graceful Ollama error handling returns clear `503` diagnostics.
- **Ubuntu WSL `unattended-upgrades` Lock:** During initial package installation in Ubuntu WSL, `apt` was briefly blocked by an active `unattended-upgrades` lock; waiting for the background upgrade process to release the lock resolved it cleanly before installing dependencies.

## Screenshots

### 1. Local Ollama Setup (`ollama list` & `curl` Response)
![Ollama pull, list, and curl response](screenshots/1_ollama.png)

### 2. Notes CRUD (`POST /notes` — `201 Created`)
![Swagger POST /notes 201 response](screenshots/2_docs_crud.png)

### 3. Local AI Q&A (`POST /ai/ask` — `201 Created`)
![Swagger POST /ai/ask 201 response](screenshots/3a_ai_ask.png)

### 4. Saved Q&A History (`GET /ai/history` — `200 OK`)
![Swagger GET /ai/history 200 response](screenshots/3b_ai_history.png)

### 5. Systemd Auto-Restart After `SIGKILL` (`systemctl status`)
![Systemd status after SIGKILL showing active running with new PID](screenshots/4_systemd_restart.png)

### 6. Health Check & `journalctl` Service Logs
![journalctl logs showing startup, request, SIGKILL, and auto-restart](screenshots/5_journalctl.png)
