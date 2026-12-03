---
name: sunum-hazirlama
description: PowerPoint (pptx) sunum hazırlama
triggers: sunum, pptx, powerpoint, slayt
---
Sunum istendiğinde:

1. Önce slayt planını çıkar (başlık + her slaytta 3-5 madde). 8-12 slaytı geçme, kullanıcı aksini istemedikçe.
2. `run_python` ile python-pptx kullan:
   ```python
   from pptx import Presentation
   from pptx.util import Inches, Pt
   prs = Presentation(); prs.slide_width = Inches(13.333); prs.slide_height = Inches(7.5)
   s = prs.slides.add_slide(prs.slide_layouts[0]); s.shapes.title.text = 'Başlık'; s.placeholders[1].text = 'Alt başlık'
   s = prs.slides.add_slide(prs.slide_layouts[1]); s.shapes.title.text = 'Konu'
   tf = s.placeholders[1].text_frame; tf.text = 'Madde 1'
   p = tf.add_paragraph(); p.text = 'Madde 2'
   s.shapes.add_picture('grafik.png', Inches(7), Inches(1.5), width=Inches(5.5))  # varsa
   prs.save('sunum.pptx')
   ```
3. Maddeler kısa olsun (tek satır). Rakamlı iddialarda kaynak/veri belirt.
4. Son slayt: özet / sonraki adımlar.
