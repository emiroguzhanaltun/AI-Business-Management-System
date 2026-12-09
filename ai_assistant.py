import json
import math
import os
import urllib.error
import urllib.request
from datetime import date, datetime
from decimal import Decimal

from database import get_connection, log_audit


def _json_compact(obj) -> str:
    def _default(o):
        if isinstance(o, Decimal):
            return float(o)
        if isinstance(o, (datetime, date)):
            return o.isoformat(sep=" ", timespec="seconds")
        return str(o)

    return json.dumps(obj, default=_default, ensure_ascii=False, separators=(",", ":"))


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return math.ceil(len(text) / 3.2)


# =====================================================================
# 1. SALT-OKUNUR PARAMETRELI VERITABANI ARACLARI (READ-ONLY TOOLS)
# =====================================================================

def tool_urun_bilgisi(urun_adi: str = "", kategori: str = "") -> list[dict]:
    """Urunlerin satis fiyati, maliyet fiyati, mevcut stogu, kritik esigi ve 30 gunluk satis hizini getirir."""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        query = """
            SELECT
                p.product_id,
                p.name,
                p.category,
                p.price,
                p.cost_price,
                p.stock,
                COALESCE(p.min_stock, 5) AS min_stock,
                COALESCE(SUM(s.quantity), 0) AS sold_30d
            FROM dbo.Products p
            LEFT JOIN dbo.Sales s
                ON p.product_id = s.product_id
                AND s.sale_date >= DATEADD(DAY, -30, GETDATE())
            WHERE p.is_active = 1
        """
        params = []
        if urun_adi and urun_adi.strip():
            query += " AND p.name LIKE ?"
            params.append(f"%{urun_adi.strip()}%")
        if kategori and kategori.strip():
            query += " AND p.category LIKE ?"
            params.append(f"%{kategori.strip()}%")

        query += " GROUP BY p.product_id, p.name, p.category, p.price, p.cost_price, p.stock, p.min_stock ORDER BY p.product_id"
        rows = cursor.execute(query, params).fetchall()

        results = []
        for r in rows:
            velocity = round(r[7] / 30.0, 2)
            days_left = round(r[5] / velocity, 1) if velocity > 0 else None
            results.append({
                "id": r[0],
                "urun_adi": r[1],
                "kategori": r[2],
                "satis_fiyati_tl": float(r[3]),
                "maliyet_fiyati_tl": float(r[4]),
                "mevcut_stok": r[5],
                "kritik_esik": r[6],
                "son_30_gun_satis": r[7],
                "tahmini_tukenme_gun": days_left,
            })
        return results
    finally:
        connection.close()


def tool_satis_ozeti(bugun_mu: bool = False) -> dict:
    """Toplam islem sayisi, satilan toplam urun adedi, toplam ciro ve toplam net kar ozetini getirir."""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        query = """
            SELECT
                COUNT(*) AS islem_sayisi,
                COALESCE(SUM(quantity), 0) AS toplam_satilan_adet,
                COALESCE(SUM(total_price), 0) AS toplam_ciro_tl,
                COALESCE(SUM(profit), 0) AS toplam_net_kar_tl
            FROM dbo.Sales
        """
        if bugun_mu:
            query += " WHERE CAST(sale_date AS DATE) = CAST(GETDATE() AS DATE)"

        row = cursor.execute(query).fetchone()
        return {
            "donem": "bugun" if bugun_mu else "tum_zamanlar",
            "satis_islem_sayisi": row[0],
            "satilan_toplam_adet": row[1],
            "toplam_ciro_tl": float(row[2]),
            "toplam_net_kar_tl": float(row[3]),
        }
    finally:
        connection.close()


def tool_en_cok_satanlar(limit: int = 5, sirala: str = "adet") -> list[dict]:
    """En cok satan veya en yuksek ciro/kar getiren urunleri siralar."""
    limit = max(1, min(int(limit or 5), 20))
    order_col = "toplam_adet DESC"
    if sirala == "ciro":
        order_col = "toplam_ciro DESC"
    elif sirala == "kar":
        order_col = "toplam_kar DESC"

    connection = get_connection()
    try:
        cursor = connection.cursor()
        rows = cursor.execute(
            f"""
            SELECT TOP ({limit})
                product_name,
                SUM(quantity) AS toplam_adet,
                SUM(total_price) AS toplam_ciro,
                SUM(profit) AS toplam_kar
            FROM dbo.Sales
            GROUP BY product_name
            ORDER BY {order_col}
            """
        ).fetchall()
        return [
            {
                "sira": idx,
                "urun_adi": r[0],
                "satilan_adet": r[1],
                "ciro_tl": float(r[2]),
                "net_kar_tl": float(r[3]),
            }
            for idx, r in enumerate(rows, start=1)
        ]
    finally:
        connection.close()


def tool_kritik_stok() -> list[dict]:
    """Stogu kritik esik seviyesinin altinda veya esit olan aktif urunleri getirir."""
    connection = get_connection()
    try:
        cursor = connection.cursor()
        rows = cursor.execute("""
            SELECT product_id, name, category, stock, COALESCE(min_stock, 5) AS min_stock, price
            FROM dbo.Products
            WHERE is_active = 1 AND stock <= COALESCE(min_stock, 5)
            ORDER BY stock ASC
        """).fetchall()
        return [
            {
                "id": r[0],
                "urun_adi": r[1],
                "kategori": r[2],
                "mevcut_stok": r[3],
                "kritik_esik": r[4],
                "satis_fiyati_tl": float(r[5]),
            }
            for r in rows
        ]
    finally:
        connection.close()


# Eski importlar icin aliaslar
tool_urun_ara = tool_urun_bilgisi
tool_stok_durumu = tool_urun_bilgisi


TOOL_REGISTRY = {
    "urun_bilgisi": tool_urun_bilgisi,
    "satis_ozeti": tool_satis_ozeti,
    "en_cok_satanlar": tool_en_cok_satanlar,
    "kritik_stok": tool_kritik_stok,
}

OLLAMA_TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "urun_bilgisi",
            "description": "Urunlerin fiyat, maliyet, stok adedi, kategori ve urun sayisi bilgilerini getirir. Tum urunler icin parametreleri bos birak.",
            "parameters": {
                "type": "object",
                "properties": {
                    "urun_adi": {"type": "string", "description": "Aranacak urun adi (tum urunler icin bos birak)"},
                    "kategori": {"type": "string", "description": "Kategori adi (tum kategoriler icin bos birak)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "satis_ozeti",
            "description": "Toplam ciro, toplam net kar, satis islem sayisi ve satilan toplam urun adedini getirir.",
            "parameters": {
                "type": "object",
                "properties": {
                    "bugun_mu": {"type": "boolean", "description": "Sadece bugunku satislar icin true, tum zamanlar icin false"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "en_cok_satanlar",
            "description": "Adet, ciro veya net kar bazinda en cok satan urunleri siralar.",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Kac urun listelenecegi (varsayilan 5)"},
                    "sirala": {"type": "string", "enum": ["adet", "ciro", "kar"], "description": "Siralama kriteri"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "kritik_stok",
            "description": "Stogu kritik esik seviyesinin altinda veya esit olan urunleri listeler.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


# =====================================================================
# 2. AJAN WORKFLOW MOTORU
# =====================================================================

class AIAssistant:

    MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
    API_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
    NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "8192"))
    MAX_TOOL_ROUNDS = 3

    def _call_ollama(self, messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.0) -> dict:
        payload = {
            "model": self.MODEL,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": self.NUM_CTX,
            },
        }
        if tools:
            payload["tools"] = tools

        raw_body = _json_compact(payload)
        prompt_tokens = estimate_tokens(raw_body)
        ctx_warning = prompt_tokens > int(self.NUM_CTX * 0.8)

        request = urllib.request.Request(
            self.API_URL,
            data=raw_body.encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))

        result["_meta"] = {
            "estimated_prompt_tokens": prompt_tokens,
            "num_ctx": self.NUM_CTX,
            "context_warning": ctx_warning,
        }
        return result

    @staticmethod
    def _classify_intent(question: str) -> str:
        """Sifir-token kural tabanli hizli istek siniflandirma."""
        q = question.lower()
        if any(k in q for k in ["maaş", "maas", "dolar", "euro", "kur", "kira", "tedarikçi", "tedarikci", "adres", "telefon", "hava"]):
            return "KAPSAM_DISI"
        if any(k in q for k in ["öner", "tavsiye", "strateji", "ne yapmalı"]):
            return "ONERI_STRATEJI"
        if any(k in q for k in ["rapor", "özet", "ciro", "kâr", "kar", "en çok", "kategori"]):
            return "RAPOR_ANALIZ"
        return "BILGI_SORUSU"

    def ask_detailed(self, question: str, actor: str = "system") -> dict:
        if not question or not question.strip():
            return {
                "answer": "Lütfen bir soru giriniz.",
                "intent": "BOS",
                "tool_calls": [],
                "steps": [],
                "token_usage": 0,
                "num_ctx": self.NUM_CTX,
            }

        steps = []
        executed_tools = []
        total_tokens = 0

        intent = self._classify_intent(question)
        steps.append({"step": "1_CLASSIFY", "detail": f"Istek sinifi: {intent}"})

        system_prompt = (
            "Sen bir isletme veri analizi asistanisin. Kullanicinin sorusunu yanitlamak icin "
            "sana verilen veritabani araclarini (tools) cagir.\n"
            "Kurallar:\n"
            "1. Urunler, stoklar veya fiyatlar sorulursa 'urun_bilgisi' aracini cagir (tum liste icin parametreleri bos birak).\n"
            "2. Ciro, kar veya satis adedi sorulursa 'satis_ozeti' aracini cagir.\n"
            "3. En cok satanlar sorulursa 'en_cok_satanlar' aracini cagir.\n"
            "4. Kritik stok sorulursa 'kritik_stok' aracini cagir.\n"
            "5. Araclardan donen veride aranan urun veya bilgi YOKSA, veya soru maas/kira/doviz/tedarikci gibi veritabaninda olmayan bir konuysa "
            "KESINLIKLE sayi uydurma ve tam olarak 'Veritabaninda bu bilgi bulunamadi.' yaz.\n"
            "6. Sayilari net ve dogru sekilde Turkce yaz."
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question},
        ]

        final_answer = ""

        for round_idx in range(1, self.MAX_TOOL_ROUNDS + 1):
            response = self._call_ollama(messages, tools=OLLAMA_TOOLS_SCHEMA, temperature=0.0)
            meta = response.get("_meta", {})
            total_tokens += meta.get("estimated_prompt_tokens", 0)

            if meta.get("context_warning"):
                steps.append({
                    "step": "CTX_WARNING",
                    "detail": f"Token sayisi ({meta['estimated_prompt_tokens']}) num_ctx ({self.NUM_CTX}) sinirina yaklasti.",
                })

            msg = response.get("message", {})
            tool_calls = msg.get("tool_calls") or []

            if not tool_calls:
                final_answer = (msg.get("content") or "").strip()
                steps.append({"step": f"3_SYNTHESIS_R{round_idx}", "detail": "Nihai yanit uretildi."})
                break

            messages.append(msg)

            for tc in tool_calls:
                fn_info = tc.get("function", {})
                fn_name = fn_info.get("name", "")
                fn_args = fn_info.get("arguments") or {}
                if isinstance(fn_args, str):
                    try:
                        fn_args = json.loads(fn_args)
                    except json.JSONDecodeError:
                        fn_args = {}

                tool_fn = TOOL_REGISTRY.get(fn_name)
                if tool_fn:
                    try:
                        tool_output = tool_fn(**fn_args)
                    except Exception as exc:
                        tool_output = {"error": str(exc)}
                else:
                    tool_output = {"error": f"Bilinmeyen arac: {fn_name}"}

                compact_out = _json_compact(tool_output)
                executed_tools.append({
                    "tool": fn_name,
                    "args": fn_args,
                    "result_preview": compact_out[:240],
                })
                steps.append({
                    "step": f"2_TOOL_CALL_R{round_idx}",
                    "detail": f"{fn_name}({fn_args}) -> {len(compact_out)} karakter sonuc",
                })

                messages.append({
                    "role": "tool",
                    "content": compact_out,
                })

        if not final_answer:
            final_answer = "Veritabanında bu bilgi bulunamadı."

        tool_names = ", ".join(t["tool"] for t in executed_tools) or "Arac cagrilmadi"
        log_audit(
            "AI_AGENT",
            "AIAssistant",
            f"[{intent}] Araclar: {tool_names} | Token: ~{total_tokens}/{self.NUM_CTX} | Soru: {question[:110]}",
            actor=actor,
        )

        return {
            "answer": final_answer,
            "intent": intent,
            "tool_calls": executed_tools,
            "steps": steps,
            "token_usage": total_tokens,
            "num_ctx": self.NUM_CTX,
        }

    def ask_context_baseline(self, question: str) -> dict:
        """Karsilastirma (Benchmark) icin V1 yontemi: Tum veriyi girintisiz JSON olarak baglama ekler."""
        products = tool_urun_bilgisi()
        summary = tool_satis_ozeti()
        top = tool_en_cok_satanlar(limit=10)

        connection = get_connection()
        try:
            cursor = connection.cursor()
            recent_rows = cursor.execute("""
                SELECT TOP 100 sale_id, product_name, quantity, unit_price, total_price, profit, sale_date
                FROM dbo.Sales
                ORDER BY sale_date DESC, sale_id DESC
            """).fetchall()
            recent_sales = [
                {
                    "id": r[0],
                    "urun": r[1],
                    "adet": r[2],
                    "birim": float(r[3]),
                    "toplam": float(r[4]),
                    "kar": float(r[5]),
                    "tarih": r[6].strftime("%Y-%m-%d %H:%M"),
                }
                for r in recent_rows
            ]
        finally:
            connection.close()

        context_json = _json_compact({
            "urunler": products,
            "satis_ozeti": summary,
            "en_cok_satanlar": top,
            "son_100_satis": recent_sales,
        })

        messages = [
            {
                "role": "system",
                "content": (
                    "Sen bir isletme analiz asistanisin. Yalnizca verilen JSON verisini kullan. "
                    "Veride olmayan hicbir sayiyi veya urunu uydurma; yoksa 'Veritabaninda bu bilgi bulunamadi.' de."
                ),
            },
            {
                "role": "user",
                "content": f"VERI:{context_json}\nSORU:{question}",
            },
        ]

        res = self._call_ollama(messages, temperature=0.0)
        meta = res.get("_meta", {})
        return {
            "answer": res.get("message", {}).get("content", "").strip(),
            "token_usage": meta.get("estimated_prompt_tokens", 0),
            "num_ctx": self.NUM_CTX,
        }

    def ask(self, question: str) -> str:
        if not question or not question.strip():
            print("Lutfen bir soru giriniz.")
            return "Lutfen bir soru giriniz."

        print("\nAjan is akisi baslatiliyor (Siniflandirma -> Arac Cagrisi -> Yanit)...")
        try:
            result = self.ask_detailed(question, actor="cli")
            print(f"[Sinif]: {result['intent']} | [Token]: ~{result['token_usage']}/{result['num_ctx']}")
            for s in result["steps"]:
                print(f"  -> {s['step']}: {s['detail']}")
            print("\n========== AI AJAN ANALIZI ==========")
            print(result["answer"])
            print("=====================================")
            return result["answer"]
        except urllib.error.URLError:
            msg = "Ollama sunucusuna baglanilamadi. Ollama'nin calistigini kontrol edin."
            print(msg)
            return msg
        except TimeoutError:
            msg = "Yapay zeka yanit verirken zaman asimina ugradi."
            print(msg)
            return msg
        except Exception as error:
            msg = f"AI asistan hatasi: {error}"
            print(msg)
            return msg