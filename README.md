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

# AI Business Management System (V3)

Python (FastAPI), Microsoft SQL Server (Docker) ve yerel Büyük Dil Modeli (`Ollama / llama3.1:8b`) tabanlı; rol tabanlı yetkilendirme (RBAC), kâr marjı analizi, stok tükenme tahmini ve **Salt-Okunur Araç Çağıran (Tool-Calling) AI Ajanı** içeren işletme yönetim sistemi.

## Mimari ve Temel Özellikler

- **Salt-Okunur Araç Çağıran AI Ajanı (`ai_assistant.py`):** Doğal dildeki istekleri sınıflandırır (`BILGI_SORUSU`, `RAPOR_ANALIZ`, `ONERI_STRATEJI`, `KAPSAM_DISI`) ve parametreli salt-okunur Python araçları (`urun_bilgisi`, `satis_ozeti`, `en_cok_satanlar`, `kritik_stok`) üzerinden veritabanını sorgular.
- **Bağlam ve Token Yönetimi:** Ollama isteklerinde `num_ctx=8192` açıkça tanımlanmıştır; istemler girintisiz JSON olarak iletilir ve token tüketimi adım bazında loglanır.
- **Rol Tabanlı Yetkilendirme (RBAC) ve Oturum Güvenliği:** `admin` (tam yetki) ve `staff` (satış ve AI sorgulama) rolleri bulunur. AI yanıtları ve bildirimler URL parametreleri yerine sunucu taraflı oturumda (`session`) taşınır.
- **Veri Bütünlüğü ve Denetim Günlüğü:** `UPDLOCK/ROWLOCK` ile eşzamanlı satış kilidi, `Decimal` para hesabı, ürün bazlı kritik stok eşiği (`min_stock`), Soft Delete arşivleme ve `AuditLogs` kaydı.
- **Otomatik Test ve Benchmark (`pytest` & `evaluate_ai.py`):** İzole test veritabanlarında çalışan 9 birim testi ve 35 soruluk karşılaştırmalı AI değerlendirme paketi.

## AI Asistan Değerlendirme Sonuçları (35 Soru)

30 veritabanı doğrulamalı soru ve 5 veritabanı dışı soru üzerinde yerel `llama3.1:8b` modeliyle elde edilen deneysel sonuçlar:

| Yöntem | Doğru Sayı Oranı (30 Soru) | "Bilgi Yok" Diyebilme (5 Soru) | Uydurma (Hallucination) Oranı | Ort. İstem Tokenı | Ort. Yanıt Süresi |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Bağlama Ekleme (Context Injection) | %16.7 | %60.0 | %71.4 | ~1153 token | 4.53 sn |
| Salt-Okunur Araç Çağırma (Tool-Calling Agent) | %83.3 | %80.0 | %17.1 | ~1495 token | 8.45 sn |

## Kurulum ve Çalıştırma

### 1. Ortam Değişkenlerini Hazırlayın
```powershell
Copy-Item .env.example .env