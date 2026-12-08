
from decimal import Decimal

from database import get_connection
from models.product import Product


class ProductManager:

    LOW_STOCK_LIMIT = 5

    @property
    def products(self):
        connection = get_connection()

        try:
            cursor = connection.cursor()

            rows = cursor.execute("""
                SELECT product_id, name, price, stock
                FROM dbo.Products
                ORDER BY product_id
            """).fetchall()

            return [
                Product(row[0], row[1], row[2], row[3])
                for row in rows
            ]

        finally:
            connection.close()

    def add_product(self, name, price, stock):
        if not name or not name.strip():
            raise ValueError("Urun adi bos olamaz!")

        product = Product(None, name.strip(), price, stock)
        connection = get_connection()

        try:
            cursor = connection.cursor()

            cursor.execute("""
                INSERT INTO dbo.Products (name, price, stock)
                VALUES (?, ?, ?)
            """, (product.name, product.price, product.stock))

            connection.commit()
            print("Urun basariyla eklendi!")

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()

    def list_products(self):
        products = self.products

        if not products:
            print("Kayitli urun bulunamadi.")
            return

        print("\n--- URUN LISTESI ---")

        for product in products:
            product.show_info()

    def find_product(self, product_id):
        connection = get_connection()

        try:
            cursor = connection.cursor()

            row = cursor.execute("""
                SELECT product_id, name, price, stock
                FROM dbo.Products
                WHERE product_id = ?
            """, product_id).fetchone()

            if row is None:
                return None

            return Product(row[0], row[1], row[2], row[3])

        finally:
            connection.close()

    def update_product(self, product_id, name=None,
                       price=None, stock=None):

        product = self.find_product(product_id)

        if product is None:
            raise ValueError("Urun bulunamadi!")

        product.update(name, price, stock)
        connection = get_connection()

        try:
            cursor = connection.cursor()

            cursor.execute("""
                UPDATE dbo.Products
                SET name = ?, price = ?, stock = ?
                WHERE product_id = ?
            """, (
                product.name,
                product.price,
                product.stock,
                product_id
            ))

            connection.commit()
            print("Urun basariyla guncellendi!")

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()

    def delete_product(self, product_id):
        connection = get_connection()

        try:
            cursor = connection.cursor()

            cursor.execute("""
                DELETE FROM dbo.Products
                WHERE product_id = ?
            """, product_id)

            if cursor.rowcount == 0:
                raise ValueError("Urun bulunamadi!")

            connection.commit()
            print("Urun basariyla silindi!")

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()

    def sell_product(self, product_id, amount):
        amount = int(amount)

        if amount <= 0:
            raise ValueError(
                "Satis miktari sifirdan buyuk olmali!"
            )

        connection = get_connection()

        try:
            cursor = connection.cursor()

            row = cursor.execute("""
                SELECT name, price, stock
                FROM dbo.Products WITH (UPDLOCK, ROWLOCK)
                WHERE product_id = ?
            """, product_id).fetchone()

            if row is None:
                raise ValueError("Urun bulunamadi!")

            name, price, stock = row

            if amount > stock:
                raise ValueError("Yetersiz stok!")

            total_price = Decimal(str(price)) * amount

            cursor.execute("""
                UPDATE dbo.Products
                SET stock = stock - ?
                WHERE product_id = ?
            """, amount, product_id)

            cursor.execute("""
                INSERT INTO dbo.Sales
                (
                    product_id,
                    product_name,
                    quantity,
                    unit_price,
                    total_price
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                product_id,
                name,
                amount,
                price,
                total_price
            ))

            connection.commit()

            print("Satis basarili!")
            print(f"Urun: {name}")
            print(f"Satilan miktar: {amount}")
            print(f"Toplam tutar: {total_price:.2f} TL")
            print(f"Kalan stok: {stock - amount}")

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()

    def list_sales(self):
        connection = get_connection()

        try:
            cursor = connection.cursor()

            rows = cursor.execute("""
                SELECT
                    sale_id,
                    product_name,
                    quantity,
                    unit_price,
                    total_price,
                    sale_date
                FROM dbo.Sales
                ORDER BY sale_date DESC, sale_id DESC
            """).fetchall()

            if not rows:
                print("Henuz satis kaydi bulunmuyor.")
                return

            print("\n--- SATIS GECMISI ---")

            for row in rows:
                print(
                    f"Satis ID: {row[0]} | "
                    f"Urun: {row[1]} | "
                    f"Miktar: {row[2]} | "
                    f"Birim fiyat: {row[3]:.2f} TL | "
                    f"Toplam: {row[4]:.2f} TL | "
                    f"Tarih: {row[5]}"
                )

        finally:
            connection.close()

    # YENI OZELLIK 1: Kritik stok kontrolu
    def show_low_stock(self):
        connection = get_connection()

        try:
            cursor = connection.cursor()

            rows = cursor.execute("""
                SELECT product_id, name, price, stock
                FROM dbo.Products
                WHERE stock <= ?
                ORDER BY stock ASC
            """, self.LOW_STOCK_LIMIT).fetchall()

            print("\n--- KRITIK STOK RAPORU ---")
            print(f"Stok siniri: {self.LOW_STOCK_LIMIT}")

            if not rows:
                print("Kritik seviyede urun bulunmuyor.")
                return

            for row in rows:
                print(
                    f"UYARI! ID: {row[0]} | "
                    f"Urun: {row[1]} | "
                    f"Stok: {row[3]} | "
                    f"Fiyat: {row[2]:.2f} TL"
                )

        finally:
            connection.close()

    # YENI OZELLIK 2: Genel satis raporu
    def show_sales_report(self):
        connection = get_connection()

        try:
            cursor = connection.cursor()

            row = cursor.execute("""
                SELECT
                    COUNT(*) AS sale_count,
                    COALESCE(SUM(quantity), 0) AS total_quantity,
                    COALESCE(SUM(total_price), 0) AS total_revenue,
                    COALESCE(
                        SUM(
                            CASE
                                WHEN CAST(sale_date AS DATE)
                                     = CAST(GETDATE() AS DATE)
                                THEN total_price
                                ELSE 0
                            END
                        ), 0
                    ) AS today_revenue
                FROM dbo.Sales
            """).fetchone()

            print("\n--- GENEL SATIS RAPORU ---")
            print(f"Satis islem sayisi: {row[0]}")
            print(f"Satilan toplam urun adedi: {row[1]}")
            print(f"Toplam ciro: {row[2]:.2f} TL")
            print(f"Bugunku ciro: {row[3]:.2f} TL")

        finally:
            connection.close()

    # YENI OZELLIK 3: En cok satilan urunler
    def show_top_products(self):
        connection = get_connection()

        try:
            cursor = connection.cursor()

            rows = cursor.execute("""
                SELECT
                    product_name,
                    SUM(quantity) AS total_quantity,
                    SUM(total_price) AS total_revenue
                FROM dbo.Sales
                GROUP BY product_name
                ORDER BY total_quantity DESC, total_revenue DESC
            """).fetchall()

            print("\n--- EN COK SATILAN URUNLER ---")

            if not rows:
                print("Rapor icin satis kaydi bulunmuyor.")
                return

            for index, row in enumerate(rows, start=1):
                print(
                    f"{index}. {row[0]} | "
                    f"Satilan adet: {row[1]} | "
                    f"Ciro: {row[2]:.2f} TL"
                )

        finally:
            connection.close()
