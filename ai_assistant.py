
import json
import urllib.request
import urllib.error

from database import get_connection


class AIAssistant:

    MODEL = "llama3.1:8b"
    API_URL = "http://localhost:11434/api/chat"

    def get_business_context(self):
        connection = get_connection()

        try:
            cursor = connection.cursor()

            # 1. Urun ve stok bilgileri
            products = cursor.execute("""
                SELECT product_id, name, price, stock
                FROM dbo.Products
                ORDER BY name
            """).fetchall()

            # 2. Genel satis bilgileri
            sales_summary = cursor.execute("""
                SELECT
                    COUNT(*) AS sale_count,
                    COALESCE(SUM(quantity), 0) AS total_quantity,
                    COALESCE(SUM(total_price), 0) AS total_revenue
                FROM dbo.Sales
            """).fetchone()

            # 3. Son 30 gunun satis bilgileri
            last_30_days = cursor.execute("""
                SELECT
                    COUNT(*) AS sale_count,
                    COALESCE(SUM(quantity), 0) AS total_quantity,
                    COALESCE(SUM(total_price), 0) AS total_revenue
                FROM dbo.Sales
                WHERE sale_date >= DATEADD(DAY, -30, GETDATE())
            """).fetchone()

            # 4. En cok satilan ilk 5 urun
            top_products = cursor.execute("""
                SELECT TOP 5
                    product_name,
                    SUM(quantity) AS total_quantity,
                    SUM(total_price) AS total_revenue
                FROM dbo.Sales
                GROUP BY product_name
                ORDER BY total_quantity DESC
            """).fetchall()

            # 5. Son 100 satis kaydi
            sales_history = cursor.execute("""
                SELECT TOP 100
                    sale_id,
                    product_name,
                    quantity,
                    unit_price,
                    total_price,
                    sale_date
                FROM dbo.Sales
                ORDER BY sale_date DESC, sale_id DESC
            """).fetchall()

            return {
                "products": [
                    {
                        "id": row[0],
                        "name": row[1],
                        "price": str(row[2]),
                        "stock": row[3]
                    }
                    for row in products
                ],

                "all_time_sales": {
                    "transaction_count": sales_summary[0],
                    "total_quantity": sales_summary[1],
                    "total_revenue": str(sales_summary[2])
                },

                "last_30_days_sales": {
                    "transaction_count": last_30_days[0],
                    "total_quantity": last_30_days[1],
                    "total_revenue": str(last_30_days[2])
                },

                "top_products": [
                    {
                        "name": row[0],
                        "quantity": row[1],
                        "revenue": str(row[2])
                    }
                    for row in top_products
                ],

                "sales_history": [
                    {
                        "sale_id": row[0],
                        "product_name": row[1],
                        "quantity": row[2],
                        "unit_price": str(row[3]),
                        "total_price": str(row[4]),
                        "sale_date": str(row[5])
                    }
                    for row in sales_history
                ],

                "sales_history_note": (
                    "Satış geçmişinde en son 100 kayıt gösterilmektedir. "
                    "Toplam ciro ve işlem sayısı ise tüm satış kayıtlarını kapsar."
                )
            }

        finally:
            connection.close()

    def ask(self, question):

        if not question or not question.strip():
            print("Lutfen bir soru giriniz.")
            return

        print("\nIsletme verileri analiz ediliyor...")

        try:
            business_data = self.get_business_context()

            system_message = """
Sen bir yapay zeka isletme yonetim asistanisin.

Sana SQL Server veritabanindan alinmis gercek isletme
verileri verilmektedir.

Kurallar:
1. Yalnizca verilen verileri kullan.
2. Verilerde bulunmayan rakamlari uydurma.
3. Toplam ciro sorularinda all_time_sales verisini esas al.
4. Tek tek satis sorularinda sales_history verisini kullan.
5. sales_history en son 100 satis kaydini icerir.
6. Bu 100 kaydi tum satis gecmisiymis gibi tanitma.
7. Urunlerin mevcut fiyatlari ile gecmis satis fiyatlarini karistirma.
8. Eksik bilgi varsa bunu acikca belirt.
9. Satis ve stok durumunu yorumla.
10. Uygulanabilir isletme onerileri sun.
11. Turkce, acik ve anlasilir cevap ver.
"""

            user_message = f"""
ISLETME VERILERI:

{json.dumps(business_data, ensure_ascii=False, indent=2)}

KULLANICININ SORUSU:

{question}
"""

            payload = {
                "model": self.MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": system_message
                    },
                    {
                        "role": "user",
                        "content": user_message
                    }
                ],
                "stream": False,
                "options": {
                    "temperature": 0.1
                }
            }

            request = urllib.request.Request(
                self.API_URL,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json"
                },
                method="POST"
            )

            with urllib.request.urlopen(
                request,
                timeout=180
            ) as response:

                result = json.loads(
                    response.read().decode("utf-8")
                )

            answer = result.get("message", {}).get(
                "content",
                "Yapay zeka cevap uretemedi."
            )

            print("\n========== AI ISLETME ANALIZI ==========")
            print(answer)
            print("========================================")
            return answer

        except urllib.error.URLError:
            message = ("Ollama sunucusuna baglanilamadi. "
                       "Ollama'nin calistigini kontrol edin.")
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
