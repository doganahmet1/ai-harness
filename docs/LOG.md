# Log (en yeni üstte)

## 2026-12-03 — İyileştirme turu 1 (eval bulgularına göre)
- Spark: main 33/50 (core 13/13, hard 20/37); full-harness tools 8/12; `make sandbox` aarch64'te 35 sn'de derlendi.
- Kök nedenler: 8B model araçları kendiliğinden kullanmıyor, kaynak vermiyor, prompt sızdırıyor, gün sayamıyor,
  tuzak sorularda düşünmeden cevap veriyor, KB'de olmayanı uyduruyor; 2 görevde GPU kuyruğu zaman aşımı.
- Eklenenler: date_calc aracı; hafıza niyet notu; skill tetikleyicileri (SKILL.md `triggers:`) ile otomatik skill
  ekleme; system prompt sızıntı koruması; web kullanıldıysa otomatik kaynak listesi; KB zayıf eşleşme uyarısı;
  LLM_THINK=auto (sözel problem algılama); zaman aşımında yeniden deneme. t_skill_email kontrolü sonuca dayalı.
- 131 test. **Sonraki:** Spark'ta `make evalfull` + `make last`.

## 2026-12-03 — feat/full-harness (v0.2)
- Planlanan 6 faz tamamlandı: çekirdek (depolama + streaming agent), dosyalar + sandbox, hafıza/RAG/skills/MCP,
  bağlam özetleme + düşünme yönlendirme + görsel, API + web arayüzü, tools eval + dokümanlar.
- Testlerin yakaladığı hatalar: Türkçe "olasılığı" (k→ğ) router'da kaçıyordu; `/work/` önek sırası; Makefile
  `start` her satırı ayrı kabukta çalıştırdığı için çift başlatıyordu; sahte sunucuda /v1/models eksikti.
- Gerçek sunucu + sahte Ollama ile uçtan uca, Playwright ile arayüz doğrulandı. 122 test.
- **Sonraki:** Spark'ta `make sandbox`, `make tools`, `make evalfull`.

## 2026-12-03 — Eval seti 50 göreve çıktı
- `evals/checks.py`: puanlama ayrı modül; yeni kontroller (TR/EN sayı biçimi, JSON alanları, madde sayısı, kelime sınırı,
  dil, ret/aşırı ret, araç zorunluluğu/yasağı, URL sayısı, tarih aritmetiği). Türkçe büyük/küçük harf (İ/ı) düzeltildi.
- `evals/tasks/hard.jsonl`: 37 zor görev; çok turlu konuşma ve `read_document` fixture'ı (belge içi injection testi).
- Golden testler 2 kontrol hatası yakaladı (İ harfi, fazla geniş kimlik regex'i) → düzeltildi. 67 unit test.
- **Sonraki:** Spark'ta `make eval` ile baseline; en zayıf kategoriye göre iyileştirme.

## 2026-12-02 — Ollama native backend
- `LLM_THINK=off` (/no_think) hız kazandırmadı (281s → 388s, aynı görevde 53s↔97s oynama).
- Ollama `/api/chat`'e geçildi (LLM_BACKEND=auto): resmi `think` parametresi + yükleme/prompt/üretim süreleri.
- `make bench` eklendi; eval özeti artık tok/s ve süre dağılımını gösteriyor. System prompt'ta tarih Türkçe (gün adıyla).

## 2026-12-02 — Spark ilk çalıştırma
- Spark'ta `make setup`/`make check` çalıştı. Ollama `localhost:11434`; modeller: gpt-oss:120b, qwen3-vl:32b/30b-a3b/8b-instruct, medai-qwen3, qwen3:8b, bge-m3.
- Hata: otomatik seçim gpt-oss:120b'yi seçti (bellek riski). Düzeltildi: sadece yüklü model seçilir.

## 2026-12-02 — v0.1 iskelet
- Spark envanteri çıkarıldı (`docs/ENVIRONMENT.md`).
- v0.1 yazıldı: LLM istemcisi, agent döngüsü, 4 araç, API, CLI, 13 görevlik eval, 10 unit test.
- Bulutta sahte modelle uçtan uca doğrulandı (araç çağrısı → sonuç → cevap, API, eval akışı).
- **Sonraki:** Spark'ta `make setup` → `make test` → `make check` → `make evalq`.
