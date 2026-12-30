import os
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.database import dispose_db
from app.main import app
from app.services.ollama import OllamaServiceError


class TestLocalAICrudAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        self.env_patcher = patch.dict(
            os.environ,
            {
                "DATABASE_PATH": self.db_path,
                "OLLAMA_BASE_URL": "http://localhost:11434",
                "OLLAMA_MODEL": "llama3.2:1b",
            },
        )
        self.env_patcher.start()
        self.client_cm = TestClient(app)
        self.client = self.client_cm.__enter__()

    def tearDown(self) -> None:
        self.client_cm.__exit__(None, None, None)
        dispose_db()
        self.env_patcher.stop()
        self.tmpdir.cleanup()

    def test_root_endpoint(self) -> None:
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["docs"], "/docs")

    def test_health_ok_and_degraded(self) -> None:
        with patch("app.main.check_ollama_health", new=AsyncMock(return_value=(True, ["llama3.2:1b"]))):
            res = self.client.get("/health")
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertEqual(body["status"], "ok")
            self.assertEqual(body["database"], "up")
            self.assertEqual(body["ollama"], "up")
            self.assertEqual(body["available_models"], ["llama3.2:1b"])

        with patch("app.main.check_ollama_health", new=AsyncMock(return_value=(False, []))):
            res = self.client.get("/health")
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertEqual(body["status"], "degraded")
            self.assertEqual(body["database"], "up")
            self.assertEqual(body["ollama"], "down")

    def test_notes_crud_search_and_filter(self) -> None:
        # Create
        create_res = self.client.post(
            "/notes",
            json={
                "title": "Systemd Notes",
                "content": "Use systemctl enable and journalctl -f for background services.",
                "tags": ["Linux", "systemd"],
            },
        )
        self.assertEqual(create_res.status_code, 201)
        note = create_res.json()
        note_id = note["id"]
        self.assertEqual(note["tags"], ["linux", "systemd"])

        # List with search and tag filter
        list_res = self.client.get("/notes", params={"search": "journalctl", "tag": "linux"})
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(list_res.json()["total"], 1)

        # Get by ID
        get_res = self.client.get(f"/notes/{note_id}")
        self.assertEqual(get_res.status_code, 200)
        self.assertEqual(get_res.json()["title"], "Systemd Notes")

        # Update
        put_res = self.client.put(
            f"/notes/{note_id}",
            json={"title": "Systemd Cheat Sheet", "tags": ["linux", "ops"]},
        )
        self.assertEqual(put_res.status_code, 200)
        self.assertEqual(put_res.json()["title"], "Systemd Cheat Sheet")
        self.assertEqual(put_res.json()["tags"], ["linux", "ops"])

        # Delete
        del_res = self.client.delete(f"/notes/{note_id}")
        self.assertEqual(del_res.status_code, 204)

        # Verify 404 after delete
        missing_res = self.client.get(f"/notes/{note_id}")
        self.assertEqual(missing_res.status_code, 404)

    def test_ai_ask_saves_history_and_uses_notes_context(self) -> None:
        # Seed a note for context
        note_res = self.client.post(
            "/notes",
            json={
                "title": "Internship Deadline",
                "content": "Submit the FastAPI and Ollama systemd project by end of day.",
                "tags": ["internship"],
            },
        )
        note_id = note_res.json()["id"]

        mock_gen = AsyncMock(return_value=("Your deadline is end of day today.", "llama3.2:1b", 142))
        with patch("app.routers.ai.generate_answer", new=mock_gen):
            ask_res = self.client.post(
                "/ai/ask",
                json={"question": "When is my internship deadline?", "use_notes_context": True},
            )

        self.assertEqual(ask_res.status_code, 201)
        qa = ask_res.json()
        self.assertEqual(qa["answer"], "Your deadline is end of day today.")
        self.assertTrue(qa["used_notes_context"])
        self.assertEqual(qa["source_note_ids"], [note_id])
        self.assertEqual(qa["response_time_ms"], 142)

        # Verify prompt included the note content
        called_prompt = mock_gen.await_args.kwargs["prompt"]
        self.assertIn("Internship Deadline", called_prompt)

        # Verify persisted in /ai/history and deletable
        hist_res = self.client.get("/ai/history")
        self.assertEqual(hist_res.status_code, 200)
        self.assertEqual(hist_res.json()["total"], 1)

        qa_id = qa["id"]
        del_res = self.client.delete(f"/ai/history/{qa_id}")
        self.assertEqual(del_res.status_code, 204)
        self.assertEqual(self.client.get(f"/ai/history/{qa_id}").status_code, 404)

    def test_ai_ask_returns_503_when_ollama_unavailable(self) -> None:
        mock_err = AsyncMock(side_effect=OllamaServiceError("Cannot connect to Ollama", status_code=503))
        with patch("app.routers.ai.generate_answer", new=mock_err):
            res = self.client.post("/ai/ask", json={"question": "Hello?"})
        self.assertEqual(res.status_code, 503)
        self.assertIn("Cannot connect to Ollama", res.json()["detail"])

    def test_summarize_note_endpoint(self) -> None:
        note_res = self.client.post(
            "/notes",
            json={
                "title": "API Architecture",
                "content": "FastAPI handles HTTP requests, SQLite stores notes and Q&A history, and Ollama runs Llama locally.",
            },
        )
        note_id = note_res.json()["id"]

        mock_gen = AsyncMock(
            return_value=("This API pairs FastAPI and SQLite with a local Ollama model.", "llama3.2:1b", 95)
        )
        with patch("app.routers.notes.generate_answer", new=mock_gen):
            sum_res = self.client.post(f"/notes/{note_id}/summarize")

        self.assertEqual(sum_res.status_code, 200)
        body = sum_res.json()
        self.assertEqual(body["note_id"], note_id)
        self.assertIn("FastAPI", body["summary"])


if __name__ == "__main__":
    unittest.main()
