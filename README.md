# ai-harness

Spark (DGX, GB10) üzerinde mevcut lokal modelleri kullanan, internete kontrollü çıkabilen genel amaçlı AI asistanı / ajan.

## Hızlı başlangıç (Spark)

```bash
git clone <repo-url> ~/ai-harness && cd ~/ai-harness
make setup     # .venv + bağımlılıklar + .env
make test      # model gerektirmeyen testler
make check     # model sunucusu bağlantısı
make chat      # terminalde sohbet
make evalq     # internetsiz eval
make eval      # tüm eval
make run       # API: http://127.0.0.1:8790
```

Sonraki güncellemeler için: `make up` (git pull + setup + test).

## API
- `GET /health` — model sunucusu durumu, aktif model, araçlar
- `POST /v1/chat/completions` — OpenAI uyumlu (stream henüz yok)
- `POST /agent` — cevap + adım/araç trace'i

## Yapı
```
app/        config, llm istemcisi, agent döngüsü, araçlar, API, CLI, system prompt
evals/      görevler (jsonl) + çalıştırıcı
tests/      sahte LLM ile unit testler
scripts/    env.sh (ortam özeti), fake_llm.py (GPU'suz test sunucusu)
docs/       geliştirme rehberi, durum, backlog, kararlar, log, eval trendi, ortam
```

Ayarlar: `.env` (bkz. `.env.example`). Geliştirme süreci: `docs/DEVELOPMENT.md`.
