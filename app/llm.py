"""OpenAI uyumlu chat-completions istemcisi (Ollama / vLLM / llama.cpp)."""
from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx

from .config import Settings, settings as default_settings

THINK_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL)
EMBED_HINTS = ("embed", "bge", "e5-", "minilm", "rerank")


def strip_thinking(text: str | None) -> str:
    """Qwen3 gibi modellerin <think> bloğunu son cevaptan çıkarır."""
    if not text:
        return ""
    text = THINK_RE.sub("", text)
    # Kapanmamış <think> varsa (kesilmiş çıktı) baştan at
    if "<think>" in text and "</think>" not in text:
        text = text.split("<think>", 1)[0]
    return text.strip()


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, cfg: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None):
        self.cfg = cfg or default_settings
        self._transport = transport
        self._model: str | None = self.cfg.llm_model or None
        self._sem = asyncio.Semaphore(max(1, self.cfg.llm_max_concurrency))

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.cfg.llm_base_url.rstrip("/"),
            timeout=self.cfg.llm_timeout,
            headers={"Authorization": f"Bearer {self.cfg.llm_api_key}"},
            transport=self._transport,
        )

    async def list_models(self) -> list[str]:
        async with self._client() as c:
            r = await c.get("/models")
            r.raise_for_status()
            return [m["id"] for m in r.json().get("data", [])]

    async def loaded_models(self) -> list[str] | None:
        """Ollama'da şu an bellekte yüklü modeller (/api/ps). Ollama değilse None."""
        root = self.cfg.llm_base_url.rstrip("/").removesuffix("/v1")
        try:
            async with httpx.AsyncClient(timeout=10, transport=self._transport) as c:
                r = await c.get(f"{root}/api/ps")
            if r.status_code != 200:
                return None
            return [m.get("name") or m.get("model") for m in r.json().get("models", [])]
        except (httpx.HTTPError, ValueError):
            return None

    async def model(self) -> str:
        """Model seçimi. LLM_MODEL boşsa ASLA yeni model yüklemez:
        paylaşımlı sunucuda büyük bir modeli yüklemek diğer servislerin modellerini bellekten atabilir."""
        if self._model:
            return self._model
        loaded = await self.loaded_models()
        if loaded is not None:
            chat = [m for m in loaded if m and not any(k in m.lower() for k in EMBED_HINTS)]
            if not chat:
                raise LLMError(
                    "LLM_MODEL boş ve Ollama'da bellekte yüklü sohbet modeli yok. "
                    "Yeni model yüklememek için otomatik seçim yapılmadı; .env içinde LLM_MODEL ayarla."
                )
            self._model = chat[0]
            return self._model
        # Ollama dışı sunucu (vLLM vb.) genelde tek model sunar ve zaten yüklüdür
        models = await self.list_models()
        if len(models) != 1:
            raise LLMError(f"LLM_MODEL boş ve sunucuda {len(models)} model var; .env içinde LLM_MODEL ayarla.")
        self._model = models[0]
        return self._model

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Tek bir model çağrısı. Dönen değer: choices[0].message (dict) + usage."""
        payload: dict[str, Any] = {
            "model": await self.model(),
            "messages": messages,
            "temperature": self.cfg.llm_temperature if temperature is None else temperature,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if max_tokens:
            payload["max_tokens"] = max_tokens

        async with self._sem:
            async with self._client() as c:
                try:
                    r = await c.post("/chat/completions", json=payload)
                except httpx.HTTPError as e:
                    raise LLMError(f"Model sunucusuna ulaşılamadı: {e}") from e
        if r.status_code >= 400:
            raise LLMError(f"Model sunucusu {r.status_code}: {r.text[:500]}")
        data = r.json()
        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError) as e:
            raise LLMError(f"Beklenmeyen cevap: {str(data)[:500]}") from e
        msg.setdefault("content", "")
        msg["_usage"] = data.get("usage", {})
        return msg
