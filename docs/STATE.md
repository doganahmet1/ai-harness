# Durum

**Sürüm:** v0.1 — Aktif faz: **F1 Çekirdek / F2 Eval / F3 Agent loop (temel)**

## Çalışan (bulutta sahte modelle doğrulandı)
- OpenAI uyumlu istemci (`app/llm.py`), model otomatik seçimi, `<think>` temizleme, eşzamanlılık sınırı (paylaşımlı GPU için 1)
- Agent döngüsü (`app/agent.py`): function calling + `<tool_call>` etiketi yedeği, max adım, araç hatasını modele geri verme, araç çıktısını "veri" olarak işaretleme
- Araçlar: `calculator` (güvenli AST), `current_time`, `web_search` (DuckDuckGo HTML / SearXNG), `web_fetch` (iç ağ adresleri engelli)
- API (`app/main.py`): `/health`, `/v1/chat/completions`, `/agent` (trace'li), `/v1/models`
- CLI (`make chat`, `make check`), eval çalıştırıcı + 13 görev (`make eval`, `make evalq`)
- 10 unit test (`make test`)

## Spark'ta henüz doğrulanmadı
- Ollama bağlantısı, gerçek modelle araç çağırma, web araçlarının internete çıkışı, baseline eval skoru

## Yok (sıradaki fazlar)
Streaming, code_exec sandbox, dosya araçları (PDF/OCR/Excel), RAG, hafıza, skills/MCP, UI
