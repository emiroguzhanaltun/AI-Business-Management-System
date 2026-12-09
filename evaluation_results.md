# AI Asistan Değerlendirme ve Karşılaştırma Raporu (35 Soru)

Veri Seti: 30 veritabanı doğrulamalı soru + 5 veritabanı dışı (kapsam dışı) soru.

| Yöntem | Doğru Sayı Oranı (30 Soru) | "Bilgi Yok" Diyebilme (5 Soru) | Uydurma (Hallucination) Oranı | Ort. İstem Tokenı | Ort. Yanıt Süresi |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Baglama Ekleme (Context Injection) | %16.7 | %60.0 | %71.4 | ~1153 token | 4.53 sn |
| Salt-Okunur Arac Cagirma (Tool-Calling Agent) | %83.3 | %80.0 | %17.1 | ~1495 token | 8.45 sn |
