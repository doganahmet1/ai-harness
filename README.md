# ai-harness

Lokal açık modeller (Ollama / vLLM) üzerinde çalışan, internete kontrollü çıkabilen genel amaçlı AI asistanı ve ajan.
Paylaşımlı bir NVIDIA DGX Spark (aarch64) sunucusu için tasarlandı; ek servis gerektirmez (SQLite + Docker).

## Neler yapabiliyor

| Yetenek | Nasıl |
|---|---|
| Sohbet, Türkçe/İngilizce | Streaming cevap, kalıcı oturumlar, uzun konuşmada otomatik özetleme |
| Güncel bilgi | `web_search` (DuckDuckGo / SearXNG) + `web_fetch` (HTML ve PDF), kaynak gösterme, güncellik hatırlatması |
| Dosyalar | Yükle → `read_file`: PDF, Word, Excel, CSV, PowerPoint, metin/kod; `write_file` |
| Kod çalıştırma | `run_python`: ağ kapalı Docker sandbox — pandas analizi, grafik, Word/Excel/PPTX/PDF üretimi |
| Bilgi bankası (RAG) | Şirket dokümanlarını ekle → `kb_search`: embedding (bge-m3) + BM25 hibrit arama, kaynaklı cevap |
| Hafıza | `remember` / `recall` / `forget`: kalıcı tercihler; TC kimlik, IBAN, kart, şifre kaydedilmez |
| Skills | `skills/<ad>/SKILL.md`: rapor, sunum, veri analizi, SAP OData, iş yazışması, web araştırması |
| Planlama | `update_plan`: çok adımlı işlerde görünür plan |
| Görsel | `analyze_image` (isteğe bağlı, `VISION_MODEL`): fotoğraf, taranmış PDF, konteyner/fatura no |
| MCP | `config/mcp.json` ile harici MCP sunucularının araçları otomatik eklenir |
| Arayüz | Web UI (tek dosya), terminal (`make chat`), OpenAI uyumlu API (Open WebUI vb. bağlanabilir) |
| Ölçüm | 62 görevlik eval (core 13, hard 37, tools 12), hız ölçümü, trace kaydı |

## Hızlı başlangıç (Spark)

```bash
git clone https://github.com/doganahmet1/ai-harness.git ~/ai-harness && cd ~/ai-harness
git checkout feat/full-harness
make setup          # .venv + bağımlılıklar + .env
make sandbox        # kod sandbox imajı (bir kez, internet gerekir; ~5 dk)
make test           # model gerektirmeyen testler
make check          # model bağlantısı (.env içinde LLM_MODEL)
make start          # arka planda başlat → http://127.0.0.1:8790
```

**Arayüze kendi bilgisayarından erişim:** VS Code Remote-SSH kullanıyorsan alttaki **Ports** sekmesinden 8790'ı
yönlendir (genelde otomatik), tarayıcıda `http://localhost:8790` aç. Ağa açmak gerekirse `.env` içinde
`HOST=0.0.0.0` ve mutlaka `API_KEYS=kullanici:uzun-rastgele-anahtar`.

Güncelleme: `make up` (pull + kurulum + test), ardından `make stop && make start`.

## Komutlar

| Komut | Ne yapar |
|---|---|
| `make start` / `stop` / `status` / `logs` | Sunucuyu arka planda yönet |
| `make run` | Ön planda çalıştır |
| `make chat` | Terminalden sohbet (`/dosya yol`, `/yeni`) |
| `make eval` | core + hard (50 görev, temel araçlar) |
| `make tools` | Tam harness görevleri (12): kod, dosya, hafıza, bilgi bankası, skills |
| `make evalfull` | 62 görevin hepsi tam harness ile |
| `make last` | Son eval'de başarısız görevler ve cevapları |
| `make bench` | Hız: düşünme açık/kapalı, tok/s |
| `make env` | Sunucu özeti (GPU, bellek, portlar) — salt okunur |

## Önemli ayarlar (`.env`)

- `LLM_MODEL` — kullanılacak model. **Boşsa yalnızca bellekte yüklü bir model seçilir; yeni model otomatik yüklenmez**
  (paylaşımlı sunucuda diğer servislerin modelini bellekten atmamak için).
- `LLM_NUM_CTX=16384` — system prompt + araç tanımları ≈ 3.800 token; Ollama'nın varsayılan penceresi yetmez.
- `LLM_THINK=off` — ölçümde 4,7x hızlı ve skor aynı. `auto`: sadece zor mantık/matematik sorularında düşünür.
- `SANDBOX_BACKEND=docker` — `make sandbox` gerekir. `none` kapatır. `local` sadece geliştirme içindir (izolasyon yok).
- `VISION_MODEL` — boş = kapalı. Bellek müsaitse `qwen3-vl:8b-instruct`.
- `TOOLS_DISABLED` — gereksiz araçları kapatmak prompt'u kısaltır ve ilk cevabı hızlandırır.

## API

- `GET /` arayüz, `GET /health` durum
- `POST /api/sessions` → `POST /api/sessions/{id}/chat` (SSE olayları: start, token, tool_call, tool_result, plan, file, compacted, final, error)
- `POST /api/sessions/{id}/files` yükle, `GET /api/sessions/{id}/files/{yol}` indir
- `GET|POST /api/kb/docs`, `POST /api/kb/search`, `GET|DELETE /api/memory`, `GET /api/skills`
- `POST /v1/chat/completions` (OpenAI uyumlu, `stream: true` destekli), `GET /v1/models`

## Yapı

```
app/
  agent.py        olay akışlı ajan döngüsü (araç çağırma, adım sınırı, güncellik hatırlatması)
  llm.py          Ollama native + OpenAI uyumlu istemci, streaming, <think> filtresi, model seçimi
  service.py      Harness: araç kayıt defteri, oturumlar, geçmiş/özet, system prompt ekleri, trace
  main.py         FastAPI uygulaması, yetkilendirme
  storage.py      SQLite (oturum, mesaj, hafıza, bilgi bankası + FTS5)
  rag.py          embedding + hibrit arama       context.py   bağlam özetleme
  router.py       düşünme yönlendirme            readers.py   PDF/DOCX/XLSX/CSV/PPTX okuma
  workspace.py    oturum çalışma alanları        mcp_client.py MCP stdio istemcisi
  tools/          web, basic, files, code, plan, memory, kb, skills, vision
  prompts/system.md, static/index.html
skills/           uzmanlık talimatları (SKILL.md)
sandbox/          kod sandbox Docker imajı
evals/            görev setleri + puanlayıcı + çalıştırıcı
tests/            sahte model sunucularıyla birim/entegrasyon testleri
docs/             geliştirme rehberi, durum, backlog, kararlar, log, eval trendi
```

Geliştirme süreci: `docs/DEVELOPMENT.md`.
