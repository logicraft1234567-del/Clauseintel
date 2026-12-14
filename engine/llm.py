"""Provider-independent LLM adapter (OpenAI-compatible chat completions: Groq, OpenAI, Together, Ollama, vLLM...).
Retries with backoff on 429/5xx, honours Retry-After, tracks tokens and latency."""
import json
import time

import httpx

from . import db
from .config import env


class LLMError(RuntimeError):
    pass


class LLM:
    @property
    def provider(self) -> str:
        return env("LLM_PROVIDER", "groq")

    @property
    def base_url(self) -> str:
        return env("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")

    @property
    def model(self) -> str:
        return env("LLM_MODEL", "llama-3.3-70b-versatile")

    @property
    def enabled(self) -> bool:
        return bool(env("LLM_API_KEY")) and env("LLM_ENABLED", "true").lower() != "false"

    def info(self) -> dict:
        return {"enabled": self.enabled, "provider": self.provider, "model": self.model, "base_url": self.base_url}

    def chat(self, messages: list[dict], *, purpose: str = "", workspace_id: int | None = None, json_mode: bool = False,
             max_tokens: int = 1200, temperature: float = 0.0) -> dict:
        if not self.enabled:
            raise LLMError("No LLM configured. Set LLM_API_KEY in .env.")
        body = {"model": self.model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        timeout = float(env("LLM_TIMEOUT_SECONDS", "60"))
        last = ""
        for attempt in range(4):
            t0 = time.time()
            try:
                r = httpx.post(f"{self.base_url}/chat/completions", json=body, timeout=timeout,
                               headers={"Authorization": f"Bearer {env('LLM_API_KEY')}"})
            except httpx.HTTPError as e:
                last = f"network error: {type(e).__name__}"
                time.sleep(1.5 * (attempt + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                last = f"HTTP {r.status_code}"
                wait = float(r.headers.get("retry-after", 2 * (attempt + 1)))
                time.sleep(min(wait, 20))
                continue
            if r.status_code in (401, 403):
                raise LLMError("The LLM provider rejected the API key (HTTP %d)." % r.status_code)
            if r.status_code >= 400:
                raise LLMError(f"LLM request failed: HTTP {r.status_code}")
            data = r.json()
            ms = int((time.time() - t0) * 1000)
            u = data.get("usage", {}) or {}
            db.run("INSERT INTO llm_usage(workspace_id,purpose,prompt_tokens,completion_tokens,latency_ms) VALUES(?,?,?,?,?)",
                   (workspace_id, purpose, u.get("prompt_tokens", 0), u.get("completion_tokens", 0), ms))
            return {"text": data["choices"][0]["message"]["content"], "usage": u, "latency_ms": ms}
        raise LLMError(f"LLM unavailable after retries ({last}).")

    def json(self, messages: list[dict], **kw) -> dict:
        out = self.chat(messages, json_mode=True, **kw)
        try:
            return json.loads(out["text"])
        except json.JSONDecodeError as e:
            raise LLMError("LLM returned invalid JSON") from e


llm = LLM()
