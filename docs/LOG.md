# Log (en yeni üstte)

## 2026-12-02 — Spark ilk çalıştırma
- Spark'ta `make setup`/`make check` çalıştı. Ollama `localhost:11434`; modeller: gpt-oss:120b, qwen3-vl:32b/30b-a3b/8b-instruct, medai-qwen3, qwen3:8b, bge-m3.
- Hata: otomatik seçim gpt-oss:120b'yi seçti (bellek riski). Düzeltildi: sadece yüklü model seçilir.

## 2026-12-02 — v0.1 iskelet
- Spark envanteri çıkarıldı (`docs/ENVIRONMENT.md`).
- v0.1 yazıldı: LLM istemcisi, agent döngüsü, 4 araç, API, CLI, 13 görevlik eval, 10 unit test.
- Bulutta sahte modelle uçtan uca doğrulandı (araç çağrısı → sonuç → cevap, API, eval akışı).
- **Sonraki:** Spark'ta `make setup` → `make test` → `make check` → `make evalq`.
