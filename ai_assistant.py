import json
import os
import re
import urllib.error
import urllib.request
from decimal import Decimal
from datetime import date, datetime

from database import get_connection, log_audit


SCHEMA_DESCRIPTION = """
Veritabani: Microsoft SQL Server (T-SQL)

Tablo 1: dbo.Products
- product_id (INT, PK): Urun kimligi
- name (NVARCHAR): Urun adi
- category (NVARCHAR): Urun kategorisi
- price (DECIMAL): Birim satis fiyati (TL)
- cost_price (DECIMAL): Birim maliyet fiyati (TL)
- stock (INT): Mevcut stok adedi
- is_active (BIT): 1 = Aktif urun, 0 = Arsivlenmis urun
- created_at (DATETIME2): Olusturulma tarihi

Tablo 2: dbo.Sales
- sale_id (INT, PK): Satis islem kimligi
- product_id (INT, FK -> dbo.Products.product_id): Satilan urunun ID'si
- product_name (NVARCHAR): Satis anindaki urun adi
- quantity (INT): Satilan adet
- unit_price (DECIMAL): Satis birim fiyati (TL)
- unit_cost (DECIMAL): Satis anindaki birim maliyet (TL)
- total_price (DECIMAL): Toplam satis tutari (TL)
- profit (DECIMAL): Satistan elde edilen net kar (TL)
- sale_date (DATETIME2): Satis tarihi ve saati

T-SQL Kurallari:
- Sadece SELECT veya WITH (CTE) sorgusu yaz.
- Satir sinirlamak icin LIMIT degil TOP kullan (orn: SELECT TOP 10 ...).
- Aktif urunler icin WHERE is_active = 1 kullan.
- Bugunun tarihi icin CAST(GETDATE() AS DATE), son N gun icin DATEADD(DAY, -N, GETDATE()) kullan.
"""

FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|EXEC|EXECUTE|MERGE|GRANT|REVOKE|DENY|BACKUP|RESTORE|XP_|SP_)\b",
    re.IGNORECASE,
)


def _json_serializer(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (datetime, date)):
        return obj.isoformat(sep=" ", timespec="seconds")
    return str(obj)


class AIAssistant:

    MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
    API_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
    MAX_SQL_RETRIES = 2

    def _call_ollama(self, system_prompt: str, user_prompt: str, temperature: float = 0.0) -> str:
        payload = {
            "model": self.MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {"temperature": temperature},
        }

        request = urllib.request.Request(
            self.API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))

        return result.get("message", {}).get("content", "").strip()

    @staticmethod
    def _extract_sql(raw_text: str) -> str:
        code_block = re.search(r"```(?:sql)?\s*(.*?)```", raw_text, re.DOTALL | re.IGNORECASE)
        sql = code_block.group(1).strip() if code_block else raw_text.strip()
        sql = sql.rstrip(";").strip()
        return sql

    @staticmethod
    def _validate_readonly_sql(sql: str) -> None:
        if not sql:
            raise ValueError("Bos SQL sorgusu uretildi.")

        if ";" in sql:
            raise ValueError("Coklu SQL ifadesine (;) izin verilmiyor.")

        normalized = sql.lstrip()
        if not (normalized.upper().startswith("SELECT") or normalized.upper().startswith("WITH")):
            raise ValueError("Guvenlik kurali: Yalnizca SELECT veya WITH sorgularina izin verilir.")

        match = FORBIDDEN_SQL_PATTERN.search(sql)
        if match:
            raise ValueError(f"Guvenlik kurali: Yasakli SQL anahtar kelimesi tespit edildi ({match.group(0)}).")

    def _generate_sql(self, question: str, previous_sql: str = "", db_error: str = "") -> str:
        system_prompt = (
            "Sen uzman bir T-SQL veri analistisin. Kullanicinin sorusunu yanitlamak icin "
            "verilen semaya uygun TEK BIR salt-okunur (SELECT) T-SQL sorgusu uret.\n"
            "Sadece SQL kodunu dondur; aciklama, selamlama veya yorum yazma.\n\n"
            + SCHEMA_DESCRIPTION
        )

        if previous_sql and db_error:
            user_prompt = (
                f"Kullanici sorusu: {question}\n\n"
                f"Onceki urettigin sorgu:\n{previous_sql}\n\n"
                f"SQL Server su hatayi verdi:\n{db_error}\n\n"
                "Hatayi duzelterek gecerli T-SQL sorgusunu yeniden yaz:"
            )
        else:
            user_prompt = f"Kullanici sorusu: {question}\n\nT-SQL sorgusu:"

        raw = self._call_ollama(system_prompt, user_prompt, temperature=0.0)
        return self._extract_sql(raw)

    def _execute_readonly_query(self, sql: str) -> list[dict]:
        self._validate_readonly_sql(sql)

        connection = get_connection()
        try:
            cursor = connection.cursor()
            cursor.execute(sql)
            columns = [col[0] for col in cursor.description] if cursor.description else []
            rows = cursor.fetchmany(100)
            return [dict(zip(columns, row)) for row in rows]
        finally:
            connection.close()

    def _get_baseline_kpi(self) -> dict:
        connection = get_connection()
        try:
            cursor = connection.cursor()
            prod = cursor.execute(
                "SELECT COUNT(*), COALESCE(SUM(stock), 0) FROM dbo.Products WHERE is_active = 1"
            ).fetchone()
            sales = cursor.execute(
                "SELECT COUNT(*), COALESCE(SUM(total_price), 0), COALESCE(SUM(profit), 0) FROM dbo.Sales"
            ).fetchone()
            return {
                "active_product_count": prod[0],
                "total_stock_units": prod[1],
                "total_sales_transactions": sales[0],
                "all_time_revenue_tl": float(sales[1]),
                "all_time_net_profit_tl": float(sales[2]),
            }
        finally:
            connection.close()

    def ask_detailed(self, question: str, actor: str = "system") -> dict:
        if not question or not question.strip():
            return {
                "answer": "Lutfen bir soru giriniz.",
                "sql": None,
                "rows": [],
                "attempts": 0,
                "used_fallback": False,
            }

        generated_sql = ""
        last_error = ""
        query_rows = []
        attempts = 0
        sql_succeeded = False

        # 1. Text-to-SQL + Self-Correction Dongusu
        for attempt in range(1, self.MAX_SQL_RETRIES + 2):
            attempts = attempt
            try:
                generated_sql = self._generate_sql(
                    question,
                    previous_sql=generated_sql,
                    db_error=last_error,
                )
                query_rows = self._execute_readonly_query(generated_sql)
                sql_succeeded = True
                break
            except (urllib.error.URLError, TimeoutError):
                raise
            except Exception as exc:
                last_error = str(exc)

        # 2. Genel KPI Baglami
        baseline = self._get_baseline_kpi()

        # 3. Sonuclari Yorumlama
        system_prompt = """
Sen bir yapay zeka isletme yonetim ve veri analizi asistanisin.
Kurallar:
1. Yalnizca sana verilen veritabani sorgu sonuclarini ve KPI ozetini kullan.
2. Verilerde bulunmayan hicbir rakami uydurma.
3. Para birimlerini TL olarak belirt.
4. Eger sorgu bos sonuc donduyse bunu acikca soyle ve nedenini yorumla.
5. Sayisal bulgulari ozetle ve uygulanabilir 1-2 kisa isletme onerisi sun.
6. Turkce, net ve profesyonel bir dille yanit ver.
"""

        if sql_succeeded:
            context_block = {
                "executed_sql": generated_sql,
                "query_result_row_count": len(query_rows),
                "query_results": query_rows,
                "general_business_kpi": baseline,
            }
        else:
            context_block = {
                "note": "Ozel SQL sorgusu dogrulanamadi; genel KPI ozeti uzerinden yanit ver.",
                "general_business_kpi": baseline,
            }

        user_prompt = (
            f"VERITABANI ANALIZ VERILERI:\n"
            f"{json.dumps(context_block, default=_json_serializer, ensure_ascii=False, indent=2)}\n\n"
            f"KULLANICININ SORUSU:\n{question}"
        )

        answer = self._call_ollama(system_prompt, user_prompt, temperature=0.15)
        if not answer:
            answer = "Yapay zeka yanit uretemedi."

        log_audit(
            "AI_QUERY",
            "AIAssistant",
            f"Soru: {question[:150]} | SQL Basarili: {sql_succeeded} (Deneme: {attempts})",
            actor=actor,
        )

        return {
            "answer": answer,
            "sql": generated_sql if sql_succeeded else None,
            "rows": query_rows,
            "attempts": attempts,
            "used_fallback": not sql_succeeded,
        }

    def ask(self, question: str) -> str:
        if not question or not question.strip():
            print("Lutfen bir soru giriniz.")
            return "Lutfen bir soru giriniz."

        print("\nIsletme verileri Text-to-SQL ile analiz ediliyor...")
        try:
            result = self.ask_detailed(question, actor="cli")
            if result["sql"]:
                print(f"\n[Uretilen SQL - Deneme {result['attempts']}]:\n{result['sql']}")
            print("\n========== AI ISLETME ANALIZI ==========")
            print(result["answer"])
            print("========================================")
            return result["answer"]

        except urllib.error.URLError:
            message = "Ollama sunucusuna baglanilamadi. Ollama'nin calistigini kontrol edin."
            print(message)
            return message
        except TimeoutError:
            message = "Yapay zeka yanit verirken zaman asimina ugradi."
            print(message)
            return message
        except Exception as error:
            message = f"AI asistan hatasi: {error}"
            print(message)
            return message