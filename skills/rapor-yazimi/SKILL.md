---
name: rapor-yazimi
description: Word (docx) formatında profesyonel rapor, tutanak veya doküman üretme
triggers: word, docx, rapor hazırla, raporu hazırla, rapor oluştur, tutanak, rapor yaz
---
Kullanıcı Word belgesi / rapor / tutanak istediğinde:

1. İçeriği önce kendin hazırla (başlıklar, bölümler); veri gerekiyorsa önce analiz et.
2. `run_python` ile python-docx kullanarak belgeyi oluştur:
   ```python
   from docx import Document
   from docx.shared import Pt, Cm
   doc = Document()
   st = doc.styles['Normal']; st.font.name = 'Calibri'; st.font.size = Pt(11)
   doc.add_heading('Rapor Başlığı', level=0)
   doc.add_paragraph('Tarih: ...')
   doc.add_heading('1. Özet', level=1)
   doc.add_paragraph('...')
   t = doc.add_table(rows=1, cols=3); t.style = 'Light Grid Accent 1'
   hdr = t.rows[0].cells; hdr[0].text = 'Kalem'  # ...
   doc.add_picture('grafik.png', width=Cm(15))  # varsa
   doc.save('rapor.docx')
   ```
3. Yapı: Başlık → Tarih/Hazırlayan → Özet (3-5 cümle) → Bulgular (alt başlıklar) → Tablo/Grafik → Sonuç ve Öneriler.
4. Uzun metinleri tek paragrafa sıkıştırma; her fikir ayrı paragraf.
5. Dosya adını içerikten türet (ör. `ekim_lojistik_raporu.docx`) ve cevabında bildir.
6. PDF istenirse reportlab ile ya da önce docx sonra ayrı PDF olarak üret (DejaVuSans fontunu kaydet: Türkçe karakter).
