---
name: veri-analizi
description: Excel/CSV verisini pandas ile analiz etme, özet tablo ve grafik üretme
triggers: excel, xlsx, csv, analiz et, analizi, grafik, pivot, ortalama, toplamı
---
Kullanıcı bir tablo verisi (xlsx, csv) üzerinde soru sorduğunda veya analiz istediğinde:

1. Önce `read_file` ile dosyanın yapısına bak (sayfalar, sütunlar, ilk satırlar). Sütun adlarını tahmin etme.
2. Hesaplamaları HER ZAMAN `run_python` içinde pandas ile yap; kafadan toplama/ortalama yapma.
   - `pd.read_excel('dosya.xlsx', sheet_name=...)`, CSV için `sep=None, engine='python'` ile ayracı otomatik bul.
   - Türkçe CSV'lerde `encoding='utf-8-sig'` dene, olmazsa `cp1254`.
   - Sayısal olması gereken sütunları `pd.to_numeric(..., errors='coerce')` ile çevir; Türkçe biçimde
     (1.234,56) ise önce `.str.replace('.', '').str.replace(',', '.')`.
3. Önce veri kalitesini raporla: satır sayısı, boş değerler, tekrar eden kayıtlar, aykırı değerler.
4. Sonuçları `print(df.to_string())` veya `to_markdown()` ile yazdır; büyük tablolarda ilk 20 satır.
5. Grafik gerekirse matplotlib ile çiz, `plt.tight_layout(); plt.savefig('grafik_adi.png', dpi=150)` ile kaydet.
   Başlık ve eksen etiketleri Türkçe olsun. Her grafik ayrı dosya.
6. Sonuç dosyası istenirse `df.to_excel('sonuc.xlsx', index=False)`.
7. Cevapta: önce 2-3 cümlelik ana bulgu, sonra rakamlarla destekleyen kısa tablo, en sonda üretilen dosyalar.
   Rakamları Türkçe biçimde yaz (1.234,56 TL).
