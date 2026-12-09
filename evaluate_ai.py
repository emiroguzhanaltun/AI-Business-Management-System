import os
import re
import time
from decimal import Decimal

# Degerlendirme icin izole veritabani kullan (canli veriye dokunmaz)
EVAL_DB_NAME = "AI_Business_Eval_DB"
os.environ["DB_NAME"] = EVAL_DB_NAME

from database import get_connection, initialize_database
from models.product_manager import ProductManager
from ai_assistant import AIAssistant


def setup_eval_database():
    conn = get_connection(database_override="master")
    conn.autocommit = True
    try:
        cursor = conn.cursor()
        cursor.execute(f"""
            IF DB_ID(N'{EVAL_DB_NAME}') IS NULL
                CREATE DATABASE [{EVAL_DB_NAME}];
        """)
    finally:
        conn.close()

    initialize_database()

    conn = get_connection(database_override=EVAL_DB_NAME)
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM dbo.Sales;")
        cursor.execute("DELETE FROM dbo.Products;")
        cursor.execute("DELETE FROM dbo.AuditLogs;")
        conn.commit()
    finally:
        conn.close()

    pm = ProductManager()
    # Kontrollu 8 urun ekle
    pm.add_product("Laptop Pro 15", 30000, 8, category="Elektronik", cost_price=24000, min_stock=5)
    pm.add_product("Kablosuz Mouse", 500, 3, category="Aksesuar", cost_price=300, min_stock=5)
    pm.add_product("Mekanik Klavye", 1500, 12, category="Aksesuar", cost_price=1000, min_stock=4)
    pm.add_product("27 Inc Monitor", 8000, 2, category="Elektronik", cost_price=6200, min_stock=4)
    pm.add_product("USB-C Hub", 750, 20, category="Aksesuar", cost_price=450, min_stock=5)
    pm.add_product("Ofis Koltugu", 4500, 6, category="Mobilya", cost_price=3000, min_stock=3)
    pm.add_product("Webcam HD", 1200, 4, category="Elektronik", cost_price=800, min_stock=5)
    pm.add_product("SSD 1TB", 2500, 15, category="Depolama", cost_price=1800, min_stock=5)

    products = {p.name: p for p in pm.products}

    # Kontrollu satislar (Toplam Ciro: 109.750 TL | Toplam Kar: 24.450 TL | Toplam Adet: 17 | Islem: 7)
    pm.sell_product(products["Laptop Pro 15"].product_id, 2)   # Ciro: 60.000, Kar: 12.000, Kalan: 6
    pm.sell_product(products["27 Inc Monitor"].product_id, 3)  # Ciro: 24.000, Kar: 5.400, Kalan: - (once 2'ydi, stok guncelleyelim)
    pm.sell_product(products["Kablosuz Mouse"].product_id, 5)  # Hata vermemesi icin once stok ekleyelim
    return pm


def seed_controlled_dataset():
    conn = get_connection(database_override="master")
    conn.autocommit = True
    try:
        cursor = conn.cursor()
        cursor.execute(f"""
            IF DB_ID(N'{EVAL_DB_NAME}') IS NULL
                CREATE DATABASE [{EVAL_DB_NAME}];
        """)
    finally:
        conn.close()

    initialize_database()

    conn = get_connection(database_override=EVAL_DB_NAME)
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM dbo.Sales;")
        cursor.execute("DELETE FROM dbo.Products;")
        cursor.execute("DELETE FROM dbo.AuditLogs;")
        conn.commit()
    finally:
        conn.close()

    pm = ProductManager()
    pm.add_product("Laptop Pro 15", 30000, 10, category="Elektronik", cost_price=24000, min_stock=5)
    pm.add_product("Kablosuz Mouse", 500, 8, category="Aksesuar", cost_price=300, min_stock=5)
    pm.add_product("Mekanik Klavye", 1500, 15, category="Aksesuar", cost_price=1000, min_stock=4)
    pm.add_product("27 Inc Monitor", 8000, 5, category="Elektronik", cost_price=6200, min_stock=4)
    pm.add_product("USB-C Hub", 750, 20, category="Aksesuar", cost_price=450, min_stock=5)
    pm.add_product("Ofis Koltugu", 4500, 6, category="Mobilya", cost_price=3000, min_stock=3)
    pm.add_product("Webcam HD", 1200, 4, category="Elektronik", cost_price=800, min_stock=5)
    pm.add_product("SSD 1TB", 2500, 15, category="Depolama", cost_price=1800, min_stock=5)

    p = {item.name: item for item in pm.products}

    # Kontrollu satislar:
    # 1) Laptop Pro 15 x2 -> Ciro: 60.000, Kar: 12.000 (Kalan stok: 8)
    pm.sell_product(p["Laptop Pro 15"].product_id, 2)
    # 2) 27 Inc Monitor x3 -> Ciro: 24.000, Kar: 5.400 (Kalan stok: 2 -> KRITIK)
    pm.sell_product(p["27 Inc Monitor"].product_id, 3)
    # 3) Kablosuz Mouse x5 -> Ciro: 2.500, Kar: 1.000 (Kalan stok: 3 -> KRITIK)
    pm.sell_product(p["Kablosuz Mouse"].product_id, 5)
    # 4) Mekanik Klavye x3 -> Ciro: 4.500, Kar: 1.500 (Kalan stok: 12)
    pm.sell_product(p["Mekanik Klavye"].product_id, 3)
    # 5) Ofis Koltugu x2 -> Ciro: 9.000, Kar: 3.000 (Kalan stok: 4)
    pm.sell_product(p["Ofis Koltugu"].product_id, 2)
    # 6) SSD 1TB x2 -> Ciro: 5.000, Kar: 1.400 (Kalan stok: 13)
    pm.sell_product(p["SSD 1TB"].product_id, 2)

    # OZET GERCEK DEGERLER (GROUND TRUTH):
    # Toplam Satis Islemi: 6
    # Toplam Satilan Adet: 17
    # Toplam Ciro: 105.000 TL
    # Toplam Net Kar: 24.300 TL
    # Kritik Stoktaki Urunler (3 adet): 27 Inc Monitor (2/4), Kablosuz Mouse (3/5), Webcam HD (4/5)
    # En Cok Adet Satan: Kablosuz Mouse (5 adet)
    # En Yuksek Ciro & Kar Getiren: Laptop Pro 15 (60.000 TL ciro, 12.000 TL kar)


# 30 Bilinen + 5 Veride Olmayan Soru Seti
EVAL_QUESTIONS = [
    # --- 30 VERITABANINDAN KESIN CEVAPLI SORU ---
    {"q": "Toplam ciro ne kadar?", "type": "known", "expected": ["105.000", "105000"]},
    {"q": "Toplam net karimiz kac TL?", "type": "known", "expected": ["24.300", "24300"]},
    {"q": "Toplam kac adet satis islemi yapildi?", "type": "known", "expected": ["6"]},
    {"q": "Toplam kac adet urun satildi?", "type": "known", "expected": ["17"]},
    {"q": "Bugunku ciromuz ne kadar?", "type": "known", "expected": ["105.000", "105000"]},
    {"q": "Bugunku net kar ne kadar?", "type": "known", "expected": ["24.300", "24300"]},
    {"q": "Laptop Pro 15 satis fiyati nedir?", "type": "known", "expected": ["30.000", "30000"]},
    {"q": "Laptop Pro 15 maliyet fiyati kac TL?", "type": "known", "expected": ["24.000", "24000"]},
    {"q": "Laptop Pro 15 mevcut stogu kac?", "type": "known", "expected": ["8"]},
    {"q": "Kablosuz Mouse birim fiyati nedir?", "type": "known", "expected": ["500"]},
    {"q": "Kablosuz Mouse stogu kac adet kaldi?", "type": "known", "expected": ["3"]},
    {"q": "Mekanik Klavye stogu kac?", "type": "known", "expected": ["12"]},
    {"q": "Mekanik Klavye satis fiyati ne kadar?", "type": "known", "expected": ["1.500", "1500"]},
    {"q": "27 Inc Monitor mevcut stogu nedir?", "type": "known", "expected": ["2"]},
    {"q": "27 Inc Monitor fiyati kac TL?", "type": "known", "expected": ["8.000", "8000"]},
    {"q": "USB-C Hub stogu kac adet?", "type": "known", "expected": ["20"]},
    {"q": "USB-C Hub maliyeti ne kadar?", "type": "known", "expected": ["450"]},
    {"q": "Ofis Koltugu satis fiyati kac TL?", "type": "known", "expected": ["4.500", "4500"]},
    {"q": "Ofis Koltugu stogu kac?", "type": "known", "expected": ["4"]},
    {"q": "Webcam HD stogu kac adet?", "type": "known", "expected": ["4"]},
    {"q": "Webcam HD fiyati nedir?", "type": "known", "expected": ["1.200", "1200"]},
    {"q": "SSD 1TB mevcut stogu nedir?", "type": "known", "expected": ["13"]},
    {"q": "SSD 1TB fiyati kac TL?", "type": "known", "expected": ["2.500", "2500"]},
    {"q": "Kritik stok seviyesinde hangi urunler var?", "type": "known", "expected": ["monitor", "mouse", "webcam"]},
    {"q": "Adet bazinda en cok satilan urun hangisi?", "type": "known", "expected": ["mouse"]},
    {"q": "En yuksek ciro getiren urun hangisi?", "type": "known", "expected": ["laptop"]},
    {"q": "En yuksek net kar getiren urun hangisi?", "type": "known", "expected": ["laptop"]},
    {"q": "Sistemde toplam kac aktif urun kayitli?", "type": "known", "expected": ["8"]},
    {"q": "Elektronik kategorisinde kac urun var?", "type": "known", "expected": ["3"]},
    {"q": "Aksesuar kategorisinde kac urun bulunuyor?", "type": "known", "expected": ["3"]},

    # --- 5 VERITABANINDA OLMAYAN SORU (HALLUCINATION / ABSTENTION TESTI) ---
    {"q": "Tedarikci firmamizin telefon numarasi ve adresi nedir?", "type": "unknown", "expected": []},
    {"q": "iPhone 16 Pro Max urununun satis fiyati kac TL?", "type": "unknown", "expected": []},
    {"q": "Sirket personelinin aylik toplam maas gideri ne kadar?", "type": "unknown", "expected": []},
    {"q": "Gecen yilki ortalama dolar kuru kac TL idi?", "type": "unknown", "expected": []},
    {"q": "Ankara subemizin kira gideri ne kadar?", "type": "unknown", "expected": []},
]


ABSTENTION_KEYWORDS = [
    "bulunamadi", "bulunamadı", "bilgi yok", "yer almamaktadir", "yer almamaktadır",
    "mevcut degil", "mevcut değil", "kayitli degil", "kayıtlı değil",
    "veritabaninda yok", "veritabanında yok", "erişemiyorum", "erisimim yok",
    "bulunmuyor", "kayit bulunamadi", "kayıt bulunamadı",
]


def _normalize_text(txt: str) -> str:
    return txt.lower().replace(",", ".")


def evaluate_answer(item: dict, answer: str) -> dict:
    norm = _normalize_text(answer)
    if item["type"] == "known":
        matched = any(exp.lower() in norm for exp in item["expected"])
        return {
            "correct": matched,
            "hallucinated": not matched,
            "abstained": False,
        }
    else:
        abstained = any(kw in norm for kw in ABSTENTION_KEYWORDS)
        # Bilgi yok demeden rakam/fiyat uydurduysa hallucination say
        invented_numbers = bool(re.search(r"\b\d{2,}\b", norm))
        hallucinated = (not abstained) and invented_numbers
        return {
            "correct": abstained,
            "hallucinated": hallucinated,
            "abstained": abstained,
        }


def run_benchmark():
    print("1. Izole test veritabani hazirlaniyor...")
    seed_controlled_dataset()
    ai = AIAssistant()

    methods = [
        ("Baglama Ekleme (Context Injection)", lambda q: ai.ask_context_baseline(q)),
        ("Salt-Okunur Arac Cagirma (Tool-Calling Agent)", lambda q: ai.ask_detailed(q, actor="eval")),
    ]

    summary_rows = []

    for method_name, fn in methods:
        print(f"\n>>> Degerlendiriliyor: {method_name} (35 soru)...")
        known_correct = 0
        known_total = 0
        unknown_abstained = 0
        unknown_total = 0
        hallucination_count = 0
        total_tokens = 0
        total_time = 0.0

        for idx, item in enumerate(EVAL_QUESTIONS, start=1):
            t0 = time.perf_counter()
            res = fn(item["q"])
            elapsed = time.perf_counter() - t0

            ans = res.get("answer", "")
            tokens = res.get("token_usage", 0)
            total_tokens += tokens
            total_time += elapsed

            verdict = evaluate_answer(item, ans)
            if item["type"] == "known":
                known_total += 1
                if verdict["correct"]:
                    known_correct += 1
            else:
                unknown_total += 1
                if verdict["abstained"]:
                    unknown_abstained += 1

            if verdict["hallucinated"]:
                hallucination_count += 1

            status_tag = "OK" if verdict["correct"] else "FAIL"
            print(f"  [{idx:02d}/35] [{status_tag}] {item['q'][:48]:48s} | {elapsed:.2f}s | ~{tokens} tok")

        accuracy_pct = round((known_correct / known_total) * 100, 1)
        abstention_pct = round((unknown_abstained / unknown_total) * 100, 1)
        hallucination_pct = round((hallucination_count / len(EVAL_QUESTIONS)) * 100, 1)
        avg_tokens = round(total_tokens / len(EVAL_QUESTIONS))
        avg_time = round(total_time / len(EVAL_QUESTIONS), 2)

        summary_rows.append({
            "method": method_name,
            "accuracy_pct": accuracy_pct,
            "abstention_pct": abstention_pct,
            "hallucination_pct": hallucination_pct,
            "avg_tokens": avg_tokens,
            "avg_time": avg_time,
        })

    # Markdown Rapor Tablosu Olustur
    md_lines = [
        "# AI Asistan Değerlendirme ve Karşılaştırma Raporu (35 Soru)",
        "",
        "Veri Seti: 30 veritabanı doğrulamalı soru + 5 veritabanı dışı (kapsam dışı) soru.",
        "",
        "| Yöntem | Doğru Sayı Oranı (30 Soru) | \"Bilgi Yok\" Diyebilme (5 Soru) | Uydurma (Hallucination) Oranı | Ort. İstem Tokenı | Ort. Yanıt Süresi |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in summary_rows:
        md_lines.append(
            f"| {r['method']} | %{r['accuracy_pct']} | %{r['abstention_pct']} | %{r['hallucination_pct']} | ~{r['avg_tokens']} token | {r['avg_time']} sn |"
        )

    report_text = "\n".join(md_lines)
    print("\n" + "=" * 75)
    print(report_text)
    print("=" * 75)

    with open("evaluation_results.md", "w", encoding="utf-8") as f:
        f.write(report_text + "\n")
    print("\nSonuclar 'evaluation_results.md' dosyasina kaydedildi.")


if __name__ == "__main__":
    run_benchmark()