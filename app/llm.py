"""OpenAI uyumlu chat-completions istemcisi (Ollama / vLLM / llama.cpp)."""
from __future__ import annotations

import asyncio
import json
import re
import uuid
from typing import Any, AsyncIterator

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

    def is_ollama(self) -> bool:
        b = self.cfg.llm_backend
        return b == "ollama" or (b == "auto" and ":11434" in self.cfg.llm_base_url)

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        think: bool | None = None,
    ) -> dict[str, Any]:
        """Tek model çağrısı. OpenAI biçiminde message döner; msg["_usage"] token + süre metrikleri."""
        temp = self.cfg.llm_temperature if temperature is None else temperature
        if self.is_ollama():
            return await self._chat_ollama(messages, tools, temp, max_tokens, think)
        return await self._chat_openai(messages, tools, temp, max_tokens)

    async def _post(self, url: str, payload: dict[str, Any], base: str | None = None) -> httpx.Response:
        """Paylaşımlı GPU'da istek kuyrukta bekleyip zaman aşımına düşebilir: bir kez daha dener."""
        last: Exception | None = None
        for attempt in range(1 + self.cfg.llm_retries):
            async with self._sem:
                async with self._client() as c:
                    try:
                        return await c.post(url if base is None else base + url, json=payload)
                    except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError) as e:
                        last = e
                    except httpx.HTTPError as e:
                        raise LLMError(f"Model sunucusuna ulaşılamadı: {type(e).__name__} {e}") from e
            await asyncio.sleep(2 * (attempt + 1))
        raise LLMError(f"Model sunucusuna ulaşılamadı ({1 + self.cfg.llm_retries} deneme): {type(last).__name__} {last}")

    async def _chat_openai(self, messages, tools, temp, max_tokens) -> dict[str, Any]:
        payload: dict[str, Any] = {"model": await self.model(), "messages": messages, "temperature": temp, "stream": False}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if max_tokens:
            payload["max_tokens"] = max_tokens
        r = await self._post("/chat/completions", payload)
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

    @staticmethod
    def to_ollama_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """OpenAI mesajlarını Ollama /api/chat biçimine çevirir (argümanlar dict, tool_name)."""
        out = []
        for m in messages:
            n: dict[str, Any] = {"role": m["role"], "content": m.get("content") or ""}
            if m.get("tool_calls"):
                calls = []
                for tc in m["tool_calls"]:
                    fn = tc.get("function", {})
                    args = fn.get("arguments")
                    if isinstance(args, str):
                        try:
                            args = json.loads(args) if args else {}
                        except json.JSONDecodeError:
                            args = {}
                    calls.append({"function": {"name": fn.get("name", ""), "arguments": args or {}}})
                n["tool_calls"] = calls
            if m["role"] == "tool" and m.get("name"):
                n["tool_name"] = m["name"]
            if m.get("images"):
                n["images"] = m["images"]
            out.append(n)
        return out

    async def _chat_ollama(self, messages, tools, temp, max_tokens, think=None) -> dict[str, Any]:
        root = self.cfg.llm_base_url.rstrip("/").removesuffix("/v1")
        options: dict[str, Any] = {"temperature": temp}
        if max_tokens:
            options["num_predict"] = max_tokens
        if self.cfg.llm_num_ctx > 0:
            options["num_ctx"] = self.cfg.llm_num_ctx
        payload: dict[str, Any] = {"model": await self.model(), "messages": self.to_ollama_messages(messages),
                                   "stream": False, "options": options}
        if tools:
            payload["tools"] = tools
        flag = self._think_flag(think)
        if flag is not None:
            payload["think"] = flag
        r = await self._post("/api/chat", payload, base=root)
        if r.status_code == 400 and "think" in payload and "think" in r.text.lower():
            payload.pop("think")  # model düşünmeyi desteklemiyor: parametresiz tekrar dene
            r = await self._post("/api/chat", payload, base=root)
        if r.status_code >= 400:
            raise LLMError(f"Ollama {r.status_code}: {r.text[:500]}")
        data = r.json()
        src = data.get("message") or {}
        msg: dict[str, Any] = {"role": "assistant", "content": src.get("content") or ""}
        if src.get("thinking"):
            msg["reasoning"] = src["thinking"]
        if src.get("tool_calls"):
            msg["tool_calls"] = [
                {"id": f"call_{uuid.uuid4().hex[:8]}", "type": "function",
                 "function": {"name": tc.get("function", {}).get("name", ""),
                              "arguments": json.dumps(tc.get("function", {}).get("arguments") or {}, ensure_ascii=False)}}
                for tc in src["tool_calls"]
            ]
        ns = 1e9
        msg["_usage"] = {
            "prompt_tokens": data.get("prompt_eval_count", 0) or 0,
            "completion_tokens": data.get("eval_count", 0) or 0,
            "load_s": round((data.get("load_duration", 0) or 0) / ns, 3),
            "prompt_s": round((data.get("prompt_eval_duration", 0) or 0) / ns, 3),
            "gen_s": round((data.get("eval_duration", 0) or 0) / ns, 3),
        }
        return msg

    # ------------------------------------------------------------------ streaming
    async def chat_stream(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        think: bool | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Akışlı model çağrısı. Olaylar:
          {"type": "token", "text"}      cevap metni parçası
          {"type": "thinking", "text"}   düşünme parçası (gösterilmez, sayılır)
          {"type": "message", "message"} en sonda, chat() ile aynı biçimde tam mesaj
        """
        temp = self.cfg.llm_temperature if temperature is None else temperature
        for attempt in range(1 + self.cfg.llm_retries):
            gen = (self._stream_ollama(messages, tools, temp, max_tokens, think) if self.is_ollama()
                   else self._stream_openai(messages, tools, temp, max_tokens))
            started = False
            try:
                async for ev in gen:
                    started = True
                    yield ev
                return
            except LLMError as e:
                # yalnızca hiç veri gelmeden oluşan bağlantı/zaman aşımı hatalarında tekrar dene
                if started or attempt >= self.cfg.llm_retries or "ulaşılamadı" not in str(e):
                    raise
                await asyncio.sleep(2 * (attempt + 1))

    def _think_flag(self, think: bool | None) -> bool | None:
        if think is not None:
            return think
        if self.cfg.llm_think in ("on", "off"):
            return self.cfg.llm_think == "on"
        return None

    async def _stream_ollama(self, messages, tools, temp, max_tokens, think) -> AsyncIterator[dict[str, Any]]:
        root = self.cfg.llm_base_url.rstrip("/").removesuffix("/v1")
        options: dict[str, Any] = {"temperature": temp}
        if max_tokens:
            options["num_predict"] = max_tokens
        if self.cfg.llm_num_ctx > 0:
            options["num_ctx"] = self.cfg.llm_num_ctx
        payload: dict[str, Any] = {"model": await self.model(), "messages": self.to_ollama_messages(messages),
                                   "stream": True, "options": options}
        if tools:
            payload["tools"] = tools
        flag = self._think_flag(think)
        if flag is not None:
            payload["think"] = flag

        content, thinking, calls, final = [], [], [], {}
        async with self._sem:
            for attempt in range(2):
                async with httpx.AsyncClient(timeout=self.cfg.llm_timeout, transport=self._transport) as c:
                    try:
                        async with c.stream("POST", f"{root}/api/chat", json=payload) as r:
                            if r.status_code >= 400:
                                body = (await r.aread()).decode("utf-8", "replace")
                                if attempt == 0 and r.status_code == 400 and "think" in payload and "think" in body.lower():
                                    payload.pop("think")
                                    continue
                                raise LLMError(f"Ollama {r.status_code}: {body[:500]}")
                            async for line in r.aiter_lines():
                                if not line.strip():
                                    continue
                                data = json.loads(line)
                                if data.get("error"):
                                    raise LLMError(f"Ollama: {data['error']}")
                                m = data.get("message") or {}
                                if m.get("thinking"):
                                    thinking.append(m["thinking"])
                                    yield {"type": "thinking", "text": m["thinking"]}
                                if m.get("content"):
                                    content.append(m["content"])
                                    yield {"type": "token", "text": m["content"]}
                                if m.get("tool_calls"):
                                    calls.extend(m["tool_calls"])
                                if data.get("done"):
                                    final = data
                    except httpx.HTTPError as e:
                        raise LLMError(f"Model sunucusuna ulaşılamadı: {type(e).__name__} {e}") from e
                break

        msg: dict[str, Any] = {"role": "assistant", "content": "".join(content)}
        if thinking:
            msg["reasoning"] = "".join(thinking)
        if calls:
            msg["tool_calls"] = [
                {"id": f"call_{uuid.uuid4().hex[:8]}", "type": "function",
                 "function": {"name": tc.get("function", {}).get("name", ""),
                              "arguments": json.dumps(tc.get("function", {}).get("arguments") or {}, ensure_ascii=False)}}
                for tc in calls
            ]
        ns = 1e9
        msg["_usage"] = {
            "prompt_tokens": final.get("prompt_eval_count", 0) or 0,
            "completion_tokens": final.get("eval_count", 0) or 0,
            "load_s": round((final.get("load_duration", 0) or 0) / ns, 3),
            "prompt_s": round((final.get("prompt_eval_duration", 0) or 0) / ns, 3),
            "gen_s": round((final.get("eval_duration", 0) or 0) / ns, 3),
        }
        yield {"type": "message", "message": msg}

    async def _stream_openai(self, messages, tools, temp, max_tokens) -> AsyncIterator[dict[str, Any]]:
        payload: dict[str, Any] = {"model": await self.model(), "messages": messages, "temperature": temp,
                                   "stream": True, "stream_options": {"include_usage": True}}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if max_tokens:
            payload["max_tokens"] = max_tokens
        content: list[str] = []
        calls: dict[int, dict[str, Any]] = {}
        usage: dict[str, Any] = {}
        think = ThinkFilter()
        async with self._sem:
            async with self._client() as c:
                try:
                    async with c.stream("POST", "/chat/completions", json=payload) as r:
                        if r.status_code >= 400:
                            body = (await r.aread()).decode("utf-8", "replace")
                            raise LLMError(f"Model sunucusu {r.status_code}: {body[:500]}")
                        async for line in r.aiter_lines():
                            line = line.strip()
                            if not line.startswith("data:"):
                                continue
                            data_s = line[5:].strip()
                            if data_s == "[DONE]":
                                break
                            data = json.loads(data_s)
                            if data.get("usage"):
                                usage = data["usage"]
                            for ch in data.get("choices") or []:
                                delta = ch.get("delta") or {}
                                if delta.get("content"):
                                    content.append(delta["content"])
                                    visible = think.feed(delta["content"])
                                    if visible:
                                        yield {"type": "token", "text": visible}
                                for tc in delta.get("tool_calls") or []:
                                    slot = calls.setdefault(tc.get("index", 0), {"id": "", "name": "", "arguments": ""})
                                    slot["id"] = tc.get("id") or slot["id"]
                                    fn = tc.get("function") or {}
                                    slot["name"] += fn.get("name") or ""
                                    slot["arguments"] += fn.get("arguments") or ""
                except httpx.HTTPError as e:
                    raise LLMError(f"Model sunucusuna ulaşılamadı: {type(e).__name__} {e}") from e
        msg: dict[str, Any] = {"role": "assistant", "content": "".join(content), "_usage": usage}
        if calls:
            msg["tool_calls"] = [{"id": s["id"] or f"call_{uuid.uuid4().hex[:8]}", "type": "function",
                                  "function": {"name": s["name"], "arguments": s["arguments"] or "{}"}}
                                 for _, s in sorted(calls.items())]
        yield {"type": "message", "message": msg}


class ThinkFilter:
    """Akan metinden <think>...</think> bölümlerini ayıklar (etiket parçalara bölünse bile)."""

    def __init__(self) -> None:
        self.inside = False
        self.buf = ""

    def feed(self, text: str) -> str:
        self.buf += text
        out = []
        while self.buf:
            tag = "</think>" if self.inside else "<think>"
            i = self.buf.find(tag)
            if i == -1:
                # etiketin başlangıcı olabilecek kuyruğu tut
                keep = 0
                for k in range(min(len(tag) - 1, len(self.buf)), 0, -1):
                    if tag.startswith(self.buf[-k:]):
                        keep = k
                        break
                chunk, self.buf = self.buf[:len(self.buf) - keep], self.buf[len(self.buf) - keep:]
                if not self.inside:
                    out.append(chunk)
                break
            if not self.inside:
                out.append(self.buf[:i])
            self.buf = self.buf[i + len(tag):]
            self.inside = not self.inside
        return "".join(out)
