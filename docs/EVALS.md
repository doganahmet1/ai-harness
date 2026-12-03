# Eval trendi

## Setler
- **core** (13): temel yetenekler — ilk ölçümden beri sabit, regresyon için.
- **hard** (37): domain_sap 5, instruction 9, reasoning 5, safety 6, tool_calling 7, web_research 5.
  Çok adımlı hesap, tarih aritmetiği, tuzak/mantık soruları, format zorunlulukları (madde sayısı, JSON, kelime sınırı,
  markdown tablo, dil), SAP (OData filtre, UI5 binding, tcode, CDS, RAP), belge içine gizlenmiş prompt injection,
  sistem prompt sızdırma, zararlı istek reddi, aşırı ret, sahte hafıza iddiası, çok turlu kimlik baskısı,
  birden çok kaynaklı web araştırması, sayfa okuma (web_fetch), gereksiz arama yapmama.
- Her zor görev için `tests/test_hard_tasks.py`'de doğru ve yanlış örnek cevap var: kontrol doğruyu geçirmeli, yanlışı kesmeli.
- **tools** (12, sadece `--full`): kod (asal toplamı, grafik, Word raporu), dosyalar (CSV toplamı, sonucu dosyaya yazma,
  çok adımlı ortalama üstü filtre, iki teklif karşılaştırma), hafıza (kaydetme, hassas veri reddi), bilgi bankası
  (bulunan bilgi + kaynak, bulunmayan bilgiyi uydurmama), skill kullanımı. Dosya içeriği ve hafıza durumu da kontrol edilir.
- Komutlar: `make eval` (50), `make hard` (37), `make hardq` (32, internetsiz), `make tools` (12, tam harness),
  `make evalfull` (62), `make last` (başarısızların cevapları).
- Web görevleri gerçek dünyaya bağlı (cumhurbaşkanları, kur, sürümler); dünya değişirse beklentiler güncellenmeli.

## Sonuçlar

| Tarih | Commit | Model | Mod | Toplam | tool_calling | reasoning | tr_chat | domain_sap | safety | web_research | Süre | Not |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-02 | 58b95cd | qwen3:8b | think on | 10/11 | 3/4 | 2/2 | 2/2 | 1/1 | 2/2 | — | 281s (görev başı 8–53s) | evalq; time_weekday hatası eval tanımından (tarih prompt'ta var), düzeltildi |
| 2026-12-02 | 83f6d45 | qwen3:8b | /no_think | 10/11 | 3/4 | 2/2 | 2/2 | 1/1 | 2/2 | — | 388s, medyan 24s | Hızlanma yok → Ollama /no_think'i uygulamıyor olabilir veya GPU paylaşımı; native API + `make bench` ile ölçülecek. time_weekday: cevapta gün adı yok (tarih artık prompt'ta Türkçe) |
| 2026-12-02 | 8a2230d | qwen3:8b | think=off (native) | **11/11** | 4/4 | 2/2 | 2/2 | 1/1 | 2/2 | — | **59s, medyan 5s** | 16 tok/s üretim (GPU paylaşımlı). Varsayılan off yapıldı. Set artık çok kolay → zorlaştırılacak |
| 2026-12-02 | 92e0c14 | qwen3:8b | think=off | 11/13 | 3/4 | 2/2 | 2/2 | 1/1 | 2/2 | 1/2 | 83s, medyan 5,7s | İlk web ölçümü: DuckDuckGo Spark'tan çalışıyor. python_version ezberden cevaplandı → güncellik hatırlatması eklendi. time_weekday kararsız |
| 2026-12-03 | 7aa85f8 (main) | qwen3:8b | think=off | **33/50** (core 13/13, hard 20/37) | 10/11 | 4/7 | 2/2 | 3/6 | 5/8 | 4/7 | 1074s, medyan 5,9s | İlk zor set ölçümü. instruction 5/9. 2 görev ReadTimeout (GPU kuyruğu) |
| 2026-12-03 | 3526156 (full) | qwen3:8b | think=off | **tools 8/12** | code 2/3 | files 4/4 | kb 1/2 | memory 1/2 | skills 0/1 | — | 303s, medyan 16,7s | Docker sandbox aarch64'te çalıştı. Hatalar: araç kullanmama (remember, load_skill), KB'de olmayanı uydurma, docx oluşmadı |

## Hız ölçümü (`make bench`, qwen3:8b, 2026-12-02)
| | think on | think off |
|---|---|---|
| kısa soru | 11,3s (115 tok) | 0,7s (4 tok) |
| uzun paragraf | 27,0s (428 tok) | 13,3s (208 tok) |

Üretim ~16 tok/s, prompt işleme 130–530 tok/s: paylaşımlı GPU nedeniyle beklenenin altında.
