import time
from typing import Optional

import httpx

from app.config import get_settings


class OllamaServiceError(Exception):
    """Raised when the local Ollama service cannot fulfill a request."""

    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


async def generate_answer(
    prompt: str,
    model: Optional[str] = None,
    system_prompt: Optional[str] = None,
) -> tuple[str, str, int]:
    """Send a prompt to the local Ollama /api/generate endpoint.

    Returns:
        Tuple of (answer_text, model_used, response_time_ms).
    """
    settings = get_settings()
    target_model = (model or settings.ollama_model).strip()
    url = f"{settings.ollama_base_url}/api/generate"

    payload: dict[str, object] = {
        "model": target_model,
        "prompt": prompt,
        "stream": False,
    }
    if system_prompt:
        payload["system"] = system_prompt

    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=settings.ollama_timeout_seconds) as client:
            response = await client.post(url, json=payload)
    except httpx.ConnectError as exc:
        raise OllamaServiceError(
            f"Cannot connect to Ollama at {settings.ollama_base_url}. "
            "Make sure Ollama is running (`ollama serve`)."
        ) from exc
    except httpx.TimeoutException as exc:
        raise OllamaServiceError(
            f"Ollama timed out after {settings.ollama_timeout_seconds}s while running '{target_model}'."
        ) from exc
    except httpx.HTTPError as exc:
        raise OllamaServiceError(f"Error communicating with Ollama: {exc}") from exc

    elapsed_ms = int((time.perf_counter() - start) * 1000)

    if response.status_code == 404:
        raise OllamaServiceError(
            f"Model '{target_model}' was not found in Ollama. Pull it first with: `ollama pull {target_model}`."
        )
    if response.status_code >= 400:
        raise OllamaServiceError(
            f"Ollama returned HTTP {response.status_code}: {response.text[:300]}"
        )

    data = response.json()
    answer = str(data.get("response", "")).strip()
    if not answer:
        raise OllamaServiceError("Ollama returned an empty response.")

    return answer, target_model, elapsed_ms


async def check_ollama_health() -> tuple[bool, list[str]]:
    """Ping Ollama /api/tags to verify availability and list pulled models."""
    settings = get_settings()
    url = f"{settings.ollama_base_url}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(url)
        if response.status_code != 200:
            return False, []
        models_payload = response.json().get("models", [])
        model_names = [m.get("name", "") for m in models_payload if m.get("name")]
        return True, model_names
    except httpx.HTTPError:
        return False, []
