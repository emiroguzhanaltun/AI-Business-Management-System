# AI Business Management System (V2)

Python (FastAPI), Microsoft SQL Server (Docker) ve yerel Büyük Dil Modeli (Ollama) tabanlı; stok, kâr marjı analizi, satış tahminleme ve güvenli **Text-to-SQL** karar destek asistanı içeren işletme yönetim sistemi.

## Temel Özellikler

- **Hibrit Text-to-SQL + Self-Correction AI Asistan:** Doğal dildeki yönetici sorularını T-SQL sorgularına dönüştürür, salt-okunur (`SELECT`-only) güvenlik doğrulamasından geçirir, SQL hatası oluşursa hatayı okuyup kendi kendini düzeltir (Self-Correction) ve sonuçları Türkçe yorumlar.
- **Kâr Marjı ve Maliyet Yönetimi:** Ürün bazında kategori, satış fiyatı, maliyet fiyatı ve net kâr marjı takibi.
- **Akıllı Stok Tükenme Tahmini:** Son 30 günlük satış hızına göre her ürünün tahmini kaç gün içinde tükeneceğini hesaplar.
- **Veri Bütünlüğü (Soft Delete):** Satış geçmişi olan ürünleri silmek yerine arşivler; geçmiş finansal raporların tutarlılığını korur.
- **Görsel Analitik ve Dışa Aktarma:** Chart.js ile günlük ciro/kâr trend grafikleri, tek tıkla Excel uyumlu CSV rapor indirme ve Denetim Günlüğü (Audit Log).
- **Çift Arayüz Desteği:** Session tabanlı korumalı Web Paneli (`app.py`) ve Konsol Uygulaması (`main.py`).

## Teknoloji Yığını

- **Backend:** Python 3.11+, FastAPI, Uvicorn, Jinja2
- **Veritabanı:** Microsoft SQL Server 2022 (Docker), `pyodbc`
- **Yapay Zekâ:** Ollama (`llama3.1:8b` yerel LLM)
- **Frontend:** HTML5, CSS3, Chart.js

## Kurulum ve Çalıştırma

### 1. Ortam Değişkenlerini Hazırlayın
`.env.example` dosyasını `.env` olarak kopyalayıp kendi veritabanı ve panel şifrelerinizi girin:
```powershell
Copy-Item .env.example .env