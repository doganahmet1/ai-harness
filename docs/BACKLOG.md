# Backlog (öncelik sırasıyla)

## P0 — Spark doğrulama (feat/full-harness)
- [ ] `make setup && make sandbox && make test` (aarch64'te imaj derleniyor mu)
- [ ] `make check` (LLM_MODEL=qwen3:8b, LLM_NUM_CTX=16384) — bellek ve ilk cevap süresi
- [ ] `make tools` ve `make evalfull` baseline → docs/EVALS.md
- [ ] `make start` + VS Code port yönlendirme ile arayüz denemesi (dosya yükle, analiz, rapor indir)
- [ ] En zayıf kategoriye göre iyileştirme (araç seçimi, prompt, araç açıklamaları)

## P1
- [ ] `date_calc` aracı (tarih aritmetiği küçük modellerde zayıf)
- [ ] Araç profilleri: soru türüne göre araç alt kümesi (prompt kısaltma, 8B modelde doğru seçim)
- [ ] Ahmet'in gerçek kullanım kalıplarından eval görevleri (gerçek veri olmadan)
- [ ] SearXNG container'ı (DuckDuckGo HTML kırılgan olabilir)
- [ ] Bilgi bankası yönetimi için yetki (şu an her kullanıcı ekleyip silebiliyor)
- [ ] Model karşılaştırma: qwen3-vl:30b-a3b (bellek müsait olduğunda) vs qwen3:8b

## P2
- [ ] Verifier geçişi (cevabı kaynak/test ile ikinci kez kontrol)
- [ ] Open WebUI bağlantı rehberi
- [ ] Taranmış PDF için sayfa render (pypdfium2) + görsel model
- [ ] Kullanıcı başına kota / rate limit
- [ ] Trace görüntüleme sayfası

## Tamamlanan
- [x] v0.1 iskelet, eval 50 görev (main)
- [x] v0.2 full harness: streaming, depolama, dosyalar, sandbox, hafıza, RAG, skills, MCP, UI, API, tools eval
