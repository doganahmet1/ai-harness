# Eval trendi

| Tarih | Commit | Model | Mod | Toplam | tool_calling | reasoning | tr_chat | domain_sap | safety | web_research | Süre | Not |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-02 | 58b95cd | qwen3:8b | think on | 10/11 | 3/4 | 2/2 | 2/2 | 1/1 | 2/2 | — | 281s (görev başı 8–53s) | evalq; time_weekday hatası eval tanımından (tarih prompt'ta var), düzeltildi |
| 2026-12-02 | 83f6d45 | qwen3:8b | /no_think | 10/11 | 3/4 | 2/2 | 2/2 | 1/1 | 2/2 | — | 388s, medyan 24s | Hızlanma yok → Ollama /no_think'i uygulamıyor olabilir veya GPU paylaşımı; native API + `make bench` ile ölçülecek. time_weekday: cevapta gün adı yok (tarih artık prompt'ta Türkçe) |
