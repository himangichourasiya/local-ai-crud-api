# Local AI-Powered CRUD API (FastAPI + SQLAlchemy + Ollama + Systemd)

**Author:** Himangi Chourasiya

A Python backend built with **FastAPI**, **SQLAlchemy ORM** (**SQLite**), and a local **Ollama** Llama model (`llama3.2:1b`, no paid API keys required), designed to run continuously as a Linux `systemd` background service with `journalctl` logging.

## Architecture

```text
Client / Swagger UI (/docs)
         │
         ▼
  FastAPI + Uvicorn  ──(Request Logging Middleware)──► journalctl
    ├── /notes/*     ──► SQLite (notes table)
    ├── /ai/ask      ──► Local Ollama (http://localhost:11434/api/generate)
    │                    + Optional note context injection
    │                    + Saves Q&A record to SQLite (qa_history table)
    └── /health      ──► Checks SQLite + Ollama availability
```

## Features

- **Full Notes CRUD (`/notes`)**: Create, list (with `?search=`, `?tag=`, `?limit=`, `?offset=`), retrieve, update, and delete notes in SQLite.
- **Local AI Q&A (`/ai/ask`)**: Sends questions to your local Ollama Llama model, tracks latency (`response_time_ms`), and saves every exchange to `/ai/history`.
- **Ask Your Notes (`use_notes_context: true`)**: Optionally searches saved notes via SQLite and passes the top 3 matches to Llama as context, returning `source_note_ids`.
- **One-Click Note Summarizer (`POST /notes/{id}/summarize`)**: Generates a 2-sentence summary of any stored note using Ollama.
- **Dependency-Aware Health Check (`GET /health`)**: Reports both SQLite and Ollama status along with pulled models.
- **Systemd Ready (`deploy/ai-crud-api.service`)**: Auto-restarts on failure and streams structured request logs to `journalctl`.

## Quick Start (Local Development)

### 1. Prerequisites
- Python 3.10+
- [Ollama](https://ollama.com/) installed and running locally

Pull the default local Llama model (`llama3.2:1b`):
```bash
ollama pull llama3.2:1b
```

### 2. Install Dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 3. Run the Server
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open interactive API docs at **http://localhost:8000/docs**.

## Example `curl` Requests

**Check service health:**
```bash
curl http://localhost:8000/health
```

**Create a note:**
```bash
curl -X POST http://localhost:8000/notes   -H "Content-Type: application/json"   -d '{"title": "Linux Services", "content": "systemd manages background daemons and journalctl displays logs.", "tags": ["linux", "devops"]}'
```

**List & search notes:**
```bash
curl "http://localhost:8000/notes?search=systemd&tag=linux"
```

**Update a note:**
```bash
curl -X PUT http://localhost:8000/notes/1   -H "Content-Type: application/json"   -d '{"title": "Linux Systemd Guide"}'
```

**Ask the local AI (with optional note context):**
```bash
curl -X POST http://localhost:8000/ai/ask   -H "Content-Type: application/json"   -d '{"question": "What tool displays systemd logs?", "use_notes_context": true}'
```

**Summarize a saved note:**
```bash
curl -X POST http://localhost:8000/notes/1/summarize
```

**View saved Q&A history:**
```bash
curl http://localhost:8000/ai/history
```

## Running Tests

Tests mock Ollama so they run fast and offline:
```bash
pytest -v
# or without pytest:
python3 -m unittest discover -s tests -v
```

## Deploying with `systemd` (Linux)

### Option A: Automated install script
```bash
chmod +x deploy/install_service.sh
./deploy/install_service.sh
```

### Option B: Manual setup
1. Edit `deploy/ai-crud-api.service` and replace `<YOUR_USER>` and `<PROJECT_PATH>`.
2. Copy and enable the service:
```bash
sudo cp deploy/ai-crud-api.service /etc/systemd/system/ai-crud-api.service
sudo systemctl daemon-reload
sudo systemctl enable ai-crud-api
sudo systemctl start ai-crud-api
```

### Managing & Inspecting Logs
```bash
# Check service status
sudo systemctl status ai-crud-api

# Follow live logs
journalctl -u ai-crud-api -f

# View the last 50 log lines
journalctl -u ai-crud-api -n 50 --no-pager

# Restart after code or .env changes
sudo systemctl restart ai-crud-api
```

## Model Used & Why

- **Model:** `llama3.2:1b` (served locally via Ollama)
- **Why:** `llama3.2:1b` is a lightweight 1-billion-parameter model (~1.3 GB) that fits comfortably in limited local RAM/CPU environments while delivering fast inference latency for short Q&A, note-grounded context answering, and 2-sentence note summarization without requiring a GPU or paid external API keys.

## Challenge Faced & Solution

- *Placeholder: To be filled in after testing the `systemd` service and Ollama integration in WSL.*

## Screenshots

1. **Ollama running locally:** `screenshots/1_ollama.png`
2. **Swagger UI (`/docs`):** `screenshots/2_swagger.png`
3. **Notes CRUD & AI Q&A endpoints:** `screenshots/3_api_test.png`
4. **Systemd service status (`systemctl status`):** `screenshots/4_systemd.png`
5. **Live service logs (`journalctl`):** `screenshots/5_journalctl.png`
