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


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    return default if v is None else v.strip().lower() not in ("0", "false", "off", "no", "")


@dataclass
class Settings:
    # OpenAI uyumlu model sunucusu (Ollama: http://localhost:11434/v1, vLLM: http://localhost:8000/v1)
    llm_base_url: str = field(default_factory=lambda: os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1"))
    # Boş bırakılırsa sunucudaki ilk model otomatik seçilir
    llm_model: str = field(default_factory=lambda: os.environ.get("LLM_MODEL", ""))
    llm_api_key: str = field(default_factory=lambda: os.environ.get("LLM_API_KEY", "none"))
    llm_timeout: int = field(default_factory=lambda: _int("LLM_TIMEOUT", 300))
    llm_retries: int = field(default_factory=lambda: _int("LLM_RETRIES", 1))
    llm_temperature: float = field(default_factory=lambda: float(os.environ.get("LLM_TEMPERATURE", "0.3")))
    # Ollama bağlam penceresi (token). Varsayılanı küçüktür; araç tanımları + system prompt sığmazsa sessizce kesilir.
    # 16384 ≈ 8B modelde ~2,4 GB KV cache. 0 = Ollama varsayılanı.
    llm_num_ctx: int = field(default_factory=lambda: _int("LLM_NUM_CTX", 16384))
    # Virgülle ayrılmış kapatılacak araçlar, örn. "analyze_image,kb_add_file"
    tools_disabled: str = field(default_factory=lambda: os.environ.get("TOOLS_DISABLED", ""))
    # Paylaşımlı GPU: aynı anda en fazla bu kadar model çağrısı
    llm_max_concurrency: int = field(default_factory=lambda: _int("LLM_MAX_CONCURRENCY", 1))

    # auto: adres :11434 ise Ollama'nın kendi API'si (/api/chat: think kontrolü + süre metrikleri), değilse OpenAI uyumlu
    llm_backend: str = field(default_factory=lambda: os.environ.get("LLM_BACKEND", "auto").lower())
    # Düşünme: "on" | "off" | "default" (modelin varsayılanı). Ollama'da think parametresi, diğerlerinde Qwen3 /no_think
    llm_think: str = field(default_factory=lambda: os.environ.get("LLM_THINK", "auto").lower())

    # Güncel bilgi soran sorularda modele web aramasını hatırlat
    recency_nudge: bool = field(default_factory=lambda: os.environ.get("RECENCY_NUDGE", "1") not in ("0", "false", "off"))

    # Niyet yönlendirmeleri (hafıza notu, skill otomatik ekleme) ve çıktı korumaları (sızıntı, kaynak ekleme)
    intent_nudges: bool = field(default_factory=lambda: _bool("INTENT_NUDGES", True))
    output_guards: bool = field(default_factory=lambda: _bool("OUTPUT_GUARDS", True))
    # Bilgi bankası: bu benzerliğin altındaki ve sorgu kelimelerini içermeyen sonuçlar "zayıf" sayılır
    kb_min_similarity: float = field(default_factory=lambda: float(os.environ.get("KB_MIN_SIMILARITY", "0.5")))

    agent_max_steps: int = field(default_factory=lambda: _int("AGENT_MAX_STEPS", 10))
    tool_output_max_chars: int = field(default_factory=lambda: _int("TOOL_OUTPUT_MAX_CHARS", 6000))

    # Web araması: SEARXNG_URL verilirse SearXNG, yoksa DuckDuckGo HTML
    searxng_url: str = field(default_factory=lambda: os.environ.get("SEARXNG_URL", ""))
    http_timeout: int = field(default_factory=lambda: _int("HTTP_TIMEOUT", 20))

    # ---- depolama / çalışma alanı ----
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("DATA_DIR") or str(ROOT / "data")))

    # ---- kod sandbox'ı ----
    sandbox_backend: str = field(default_factory=lambda: os.environ.get("SANDBOX_BACKEND", "docker").lower())
    sandbox_image: str = field(default_factory=lambda: os.environ.get("SANDBOX_IMAGE", "ai-harness-sandbox:latest"))
    sandbox_memory: str = field(default_factory=lambda: os.environ.get("SANDBOX_MEMORY", "1g"))
    sandbox_cpus: float = field(default_factory=lambda: float(os.environ.get("SANDBOX_CPUS", "1")))
    sandbox_timeout: int = field(default_factory=lambda: _int("SANDBOX_TIMEOUT", 60))

    # ---- hafıza / bilgi bankası / görsel ----
    memory_enabled: bool = field(default_factory=lambda: _bool("MEMORY_ENABLED", True))
    embed_model: str = field(default_factory=lambda: os.environ.get("EMBED_MODEL", "bge-m3:latest"))
    kb_enabled: bool = field(default_factory=lambda: _bool("KB_ENABLED", True))
    vision_model: str = field(default_factory=lambda: os.environ.get("VISION_MODEL", ""))
    skills_dir: Path = field(default_factory=lambda: Path(os.environ.get("SKILLS_DIR") or str(ROOT / "skills")))
    mcp_config: Path = field(default_factory=lambda: Path(os.environ.get("MCP_CONFIG") or str(ROOT / "config" / "mcp.json")))

    # ---- bağlam yönetimi ----
    context_max_tokens: int = field(default_factory=lambda: _int("CONTEXT_MAX_TOKENS", 8000))
    context_keep_recent: int = field(default_factory=lambda: _int("CONTEXT_KEEP_RECENT", 6))

    # ---- erişim ----
    # "kullanici:anahtar,kullanici2:anahtar2" — boşsa yetkilendirme yok (sadece 127.0.0.1'de çalıştır)
    api_keys: str = field(default_factory=lambda: os.environ.get("API_KEYS", ""))

    host: str = field(default_factory=lambda: os.environ.get("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _int("PORT", 8790))

    assistant_name: str = field(default_factory=lambda: os.environ.get("ASSISTANT_NAME", "Genel AI"))
    organization: str = field(default_factory=lambda: os.environ.get("ORGANIZATION", "Local"))


settings = Settings()
