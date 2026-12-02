# Backlog (öncelik sırasıyla)

## P0
- [ ] **Spark'ta ilk kurulum**: `make setup`, `make test` yeşil. *Kabul:* 10/10 test.
- [ ] **Model bağlantısı**: `make check` Ollama modelini görüyor ve cevap alıyor. *Kabul:* deneme cevabı geliyor; gerekirse `.env` LLM_BASE_URL/LLM_MODEL ayarlandı.
- [ ] **Baseline eval**: `make evalq`, sonra `make eval`. *Kabul:* skorlar `docs/EVALS.md`'de.
- [ ] **Web erişimi**: DuckDuckGo Spark'tan çalışıyor mu? Çalışmıyorsa SearXNG container'ı (ayrı port, kaynak limitli) planla.

## P1
- [ ] Streaming (SSE) `/v1/chat/completions` — Open WebUI vb. arayüzler için
- [x] Eval setini 50 göreve çıkar (2026-12-03)
- [ ] Zor set baseline'ı al, en zayıf kategoriyi iyileştir
- [ ] Ahmet'in gerçek kullanım kalıplarından görev ekle (gerçek veri olmadan)
- [ ] `date_calc` aracı (tarih aritmetiği küçük modellerde zayıf)
- [ ] `code_exec`: Docker sandbox (ağ kapalı, CPU/RAM/süre limitli, tek kullanımlık container)
- [ ] Dosya araçları v1: PDF metin çıkarma, Excel/CSV okuma + pandas analizi
- [ ] Trace log'u (JSONL) — her istek: adımlar, araçlar, süre, token

## P2
- [ ] Model karşılaştırma: Ollama 27B vs mevcut vLLM süreci (bellek izin verirse)
- [ ] Planner + verifier geçişi
- [ ] Context sıkıştırma (uzun konuşmalar)
- [ ] RAG (embedding + vektör DB), kullanıcı hafızası
- [ ] Skills klasörü yükleyici, MCP client
- [ ] UI (Open WebUI bağlantısı veya kendi React arayüzü)
