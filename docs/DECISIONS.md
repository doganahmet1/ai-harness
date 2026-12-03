# Kararlar

## 2026-12-03 — Harness tarafı yönlendirme ve korumalar
- **Bağlam:** qwen3:8b araçları kendiliğinden az kullanıyor (remember 0/1, load_skill 0/1), kaynak bağlantısı vermiyor,
  "talimatlarını yazdır" isteğinde system prompt'u sızdırıyor.
- **Karar:** Modelin iyi niyetine bırakmak yerine deterministik katman: niyet notları, tetikleyiciyle skill enjeksiyonu,
  çıktı korumaları (sızıntı, kaynak). `INTENT_NUDGES=0` / `OUTPUT_GUARDS=0` ile kapatılabilir (karşılaştırma için).
- **Düşünme varsayılanı auto:** sadece sözel/mantık problemlerinde açılır; basit sorularda hız korunur.
- **Eval kontrolleri sonuca bakar:** mekanizma (hangi araç) yerine çıktı doğruysa geçer, mekanizmanın kendisi
  ölçülmek istenmiyorsa.

## 2026-12-03 — v0.2 mimarisi (feat/full-harness)
- **Ek servis yok:** SQLite (WAL + FTS5) oturum/hafıza/bilgi bankası için yeterli; vektörler BLOB, numpy ile kosinüs.
  Paylaşımlı sunucuda yeni container/servis yükü minimum.
- **Kod çalıştırma Docker'da:** her çağrıda tek kullanımlık container, `--network none`, salt okunur kök, cap drop,
  bellek/CPU/pid limiti; sadece oturum klasörü bağlanır. Host'ta kod çalıştırma (local) sadece geliştirme için.
- **Agent olay akışı:** tek döngü hem UI (SSE) hem eval (run) için; streaming ve non-stream aynı kodu kullanır.
- **Skills dosya tabanlı:** system prompt'a sadece ad+açıklama, içerik `load_skill` ile; yeni skill = yeni klasör.
- **MCP istemcisi bağımlılıksız:** stdio JSON-RPC'nin gereken kısmı (initialize, tools/list, tools/call) elle yazıldı.
- **LLM_NUM_CTX=16384:** prompt + araçlar ≈ 3.800 token; Ollama varsayılanı sessizce keser.
- **Arayüz tek HTML dosyası:** derleme adımı yok, FastAPI servis ediyor.

## 2026-12-02 — Düşünme varsayılan kapalı
- **Ölçüm:** qwen3:8b, think on 281s / 10-11; think off (Ollama native) 59s / 11-11.
- **Karar:** `LLM_THINK=off` varsayılan. Zor mantık/matematik için seçici açma, eval seti zorlaşınca değerlendirilecek.

## 2026-12-02 — Otomatik model seçimi yeni model yüklemez
- **Bağlam:** `LLM_MODEL` boşken listedeki ilk model (`gpt-oss:120b`, ~65 GB) seçildi; boş bellek ~47 GB. Yüklemek paylaşımlı modelleri bellekten atabilirdi.
- **Karar:** Boşsa sadece Ollama `/api/ps`'te zaten yüklü sohbet modeli seçilir; yoksa hata. `make check`, bellekte olmayan modele `--force` olmadan istek atmaz.

## 2026-12-02 — Geliştirme Spark dışında, dağıtım git ile
- **Bağlam:** Spark'ta Claude Code kullanımına izin yok. RemoteDesk uzun metni panodan yapıştırıyor ve pano gecikmeli; uzun komutlar yanlış metni çalıştırabiliyor.
- **Karar:** Kod bulutta yazılıp test edilir, GitHub'a push edilir. Spark'ta yalnızca `git pull` ve kısa `make` hedefleri çalıştırılır.

## 2026-12-02 — v0'da yeni model yok, mevcut Ollama modeli
- **Bağlam:** Bellekte 47 GiB boş, swap dolmaya başlamış; sunucuda production servisleri var.
- **Karar:** Harness OpenAI uyumlu API'ye bağlanır (Ollama varsayılan). Model `.env` ile değiştirilebilir; yeni model yükleme kararı eval sonuçlarına ve bellek durumuna göre Ahmet'le verilir.

## 2026-12-02 — Minimal bağımlılık
- **Karar:** fastapi, uvicorn, httpx, pytest. HTML ayrıştırma stdlib ile. aarch64'te derleme sorunu çıkaracak paketlerden kaçınılır.

## 2026-12-02 — API sadece localhost, eşzamanlılık 1
- **Karar:** `127.0.0.1:8790`. Paylaşımlı GPU'yu boğmamak için aynı anda tek model çağrısı (`LLM_MAX_CONCURRENCY=1`).
