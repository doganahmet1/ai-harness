# Durum

**Dal:** `feat/full-harness` (v0.2) — `main` v0.1 olarak sabit kalıyor (eval baseline'ı orada).

## Var ve testli (bulutta, sahte model sunucularıyla; 122 test)
- Olay akışlı agent + Ollama native/OpenAI SSE streaming, `<think>` filtresi, LLM_THINK=off|on|auto
- SQLite: oturumlar, mesajlar, özet, hafıza, bilgi bankası (FTS5 + embedding)
- Araçlar (16): calculator, current_time, web_search, web_fetch (HTML+PDF), list_files, read_file, write_file,
  run_python (docker sandbox), update_plan, remember, recall, forget, kb_search, kb_add_file, load_skill,
  analyze_image (VISION_MODEL ile) + MCP araçları
- 6 skill, MCP stdio istemcisi, bağlam özetleme, trace (data/traces)
- HTTP API (oturum, SSE, dosya, KB, hafıza, OpenAI uyumlu stream), API anahtarı, kullanıcı izolasyonu
- Web arayüzü (Playwright ile tarayıcıda doğrulandı), terminal arayüzü
- Eval: core 13 + hard 37 + tools 12; `--full` modu

## Spark'ta henüz doğrulanmadı
- `make sandbox` (aarch64 imaj derlemesi), docker sandbox ile run_python
- Gerçek modelle (qwen3:8b) 16 araçla davranış, num_ctx=16384 ile bellek/hız
- bge-m3 embedding, web arayüzü port yönlendirme
- `make evalfull` baseline

## Bilinen riskler
- Prompt + araçlar ≈ 3.800 token; ilk adım prompt işleme süresi (paylaşımlı GPU'da 130–530 tok/s) uzun olabilir.
  Ollama aynı önek için önbellek kullanır; ölçülecek. Gerekirse TOOLS_DISABLED ile araç azalt.
- 8B model 16 araç arasında yanlış seçim yapabilir → tools eval'i bunu ölçecek.
