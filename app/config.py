"""Ayarlar: tamamı ortam değişkeni / .env ile değiştirilebilir."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Bağımlılık eklememek için minimal .env okuyucu (KEY=VALUE satırları)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    # OpenAI uyumlu model sunucusu (Ollama: http://localhost:11434/v1, vLLM: http://localhost:8000/v1)
    llm_base_url: str = field(default_factory=lambda: os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1"))
    # Boş bırakılırsa sunucudaki ilk model otomatik seçilir
    llm_model: str = field(default_factory=lambda: os.environ.get("LLM_MODEL", ""))
    llm_api_key: str = field(default_factory=lambda: os.environ.get("LLM_API_KEY", "none"))
    llm_timeout: int = field(default_factory=lambda: _int("LLM_TIMEOUT", 300))
    llm_temperature: float = field(default_factory=lambda: float(os.environ.get("LLM_TEMPERATURE", "0.3")))
    # Paylaşımlı GPU: aynı anda en fazla bu kadar model çağrısı
    llm_max_concurrency: int = field(default_factory=lambda: _int("LLM_MAX_CONCURRENCY", 1))

    # auto: adres :11434 ise Ollama'nın kendi API'si (/api/chat: think kontrolü + süre metrikleri), değilse OpenAI uyumlu
    llm_backend: str = field(default_factory=lambda: os.environ.get("LLM_BACKEND", "auto").lower())
    # Düşünme: "on" | "off" | "default" (modelin varsayılanı). Ollama'da think parametresi, diğerlerinde Qwen3 /no_think
    llm_think: str = field(default_factory=lambda: os.environ.get("LLM_THINK", "off").lower())

    # Güncel bilgi soran sorularda modele web aramasını hatırlat
    recency_nudge: bool = field(default_factory=lambda: os.environ.get("RECENCY_NUDGE", "1") not in ("0", "false", "off"))

    agent_max_steps: int = field(default_factory=lambda: _int("AGENT_MAX_STEPS", 8))
    tool_output_max_chars: int = field(default_factory=lambda: _int("TOOL_OUTPUT_MAX_CHARS", 6000))

    # Web araması: SEARXNG_URL verilirse SearXNG, yoksa DuckDuckGo HTML
    searxng_url: str = field(default_factory=lambda: os.environ.get("SEARXNG_URL", ""))
    http_timeout: int = field(default_factory=lambda: _int("HTTP_TIMEOUT", 20))

    host: str = field(default_factory=lambda: os.environ.get("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _int("PORT", 8790))

    assistant_name: str = field(default_factory=lambda: os.environ.get("ASSISTANT_NAME", "Genel AI"))
    organization: str = field(default_factory=lambda: os.environ.get("ORGANIZATION", "Local"))


settings = Settings()
