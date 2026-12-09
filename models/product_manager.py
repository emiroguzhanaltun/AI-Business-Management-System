from decimal import Decimal
from database import get_connection, log_audit
from models.product import Product


class ProductManager:

    LOW_STOCK_LIMIT = 5

    @property
    def products(self):
        return self.get_products(include_inactive=False)

    def get_products(self, include_inactive: bool = False):
        connection = get_connection()
        try:
            cursor = connection.cursor()
            query = """
                SELECT product_id, name, price, stock, category, cost_price, is_active
                FROM dbo.Products
            """
            if not include_inactive:
                query += " WHERE is_active = 1"
            query += " ORDER BY product_id"

            rows = cursor.execute(query).fetchall()
            return [
                Product(row[0], row[1], row[2], row[3], row[4], row[5], row[6])
                for row in rows
            ]
        finally:
            connection.close()

    def add_product(
        self,
        name,
        price,
        stock,
        category="Genel",
        cost_price=0,
        actor="system",
    ):
        if not name or not name.strip():
            raise ValueError("Urun adi bos olamaz!")

        product = Product(
            None,
            name.strip(),
            price,
            stock,
            category=category or "Genel",
            cost_price=cost_price,
        )
        connection = get_connection()

        try:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO dbo.Products (name, category, price, cost_price, stock, is_active)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (
                    product.name,
                    product.category,
                    product.price,
                    product.cost_price,
                    product.stock,
                ),
            )
            connection.commit()
            log_audit(
                "CREATE",
                "Product",
                f"{product.name} ({product.category}) eklendi. Fiyat: {product.price} TL, Stok: {product.stock}",
                actor=actor,
            )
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
            row = cursor.execute(
                """
                SELECT product_id, name, price, stock, category, cost_price, is_active
                FROM dbo.Products
                WHERE product_id = ?
                """,
                product_id,
            ).fetchone()

            if row is None:
                return None

            return Product(row[0], row[1], row[2], row[3], row[4], row[5], row[6])
        finally:
            connection.close()

    def update_product(
        self,
        product_id,
        name=None,
        price=None,
        stock=None,
        category=None,
        cost_price=None,
        actor="system",
    ):
        product = self.find_product(product_id)
        if product is None:
            raise ValueError("Urun bulunamadi!")

        product.update(name, price, stock, category=category, cost_price=cost_price)
        connection = get_connection()

        try:
            cursor = connection.cursor()
            cursor.execute(
                """
                UPDATE dbo.Products
                SET name = ?, category = ?, price = ?, cost_price = ?, stock = ?
                WHERE product_id = ?
                """,
                (
                    product.name,
                    product.category,
                    product.price,
                    product.cost_price,
                    product.stock,
                    product_id,
                ),
            )
            connection.commit()
            log_audit(
                "UPDATE",
                "Product",
                f"ID #{product_id} ({product.name}) guncellendi. Yeni Fiyat: {product.price} TL, Yeni Stok: {product.stock}",
                actor=actor,
            )
            print("Urun basariyla guncellendi!")

        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def delete_product(self, product_id, actor="system"):
        """Satis gecmisi varsa Soft Delete (arsivleme), yoksa kalici silme uygular."""
        product = self.find_product(product_id)
        if product is None:
            raise ValueError("Urun bulunamadi!")

        connection = get_connection()
        try:
            cursor = connection.cursor()
            sale_count = cursor.execute(
                "SELECT COUNT(*) FROM dbo.Sales WHERE product_id = ?",
                product_id,
            ).fetchone()[0]

            if sale_count > 0:
                cursor.execute(
                    "UPDATE dbo.Products SET is_active = 0 WHERE product_id = ?",
                    product_id,
                )
                connection.commit()
                log_audit(
                    "ARCHIVE",
                    "Product",
                    f"ID #{product_id} ({product.name}) satis gecmisi ({sale_count} islem) oldugu icin arsivlendi.",
                    actor=actor,
                )
                print("Urun satis gecmisi bulundugu icin arsivlendi (pasife alindi).")
                return "archived"
            else:
                cursor.execute(
                    "DELETE FROM dbo.Products WHERE product_id = ?",
                    product_id,
                )
                connection.commit()
                log_audit(
                    "DELETE",
                    "Product",
                    f"ID #{product_id} ({product.name}) kalici olarak silindi.",
                    actor=actor,
                )
                print("Urun basariyla silindi!")
                return "deleted"

        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def restore_product(self, product_id, actor="system"):
        connection = get_connection()
        try:
            cursor = connection.cursor()
            cursor.execute(
                "UPDATE dbo.Products SET is_active = 1 WHERE product_id = ?",
                product_id,
            )
            if cursor.rowcount == 0:
                raise ValueError("Urun bulunamadi!")
            connection.commit()
            log_audit(
                "RESTORE",
                "Product",
                f"ID #{product_id} arsivden geri yuklendi.",
                actor=actor,
            )
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def sell_product(self, product_id, amount, actor="system"):
        amount = int(amount)
        if amount <= 0:
            raise ValueError("Satis miktari sifirdan buyuk olmali!")

        connection = get_connection()

        try:
            cursor = connection.cursor()
            row = cursor.execute(
                """
                SELECT name, price, cost_price, stock, is_active
                FROM dbo.Products WITH (UPDLOCK, ROWLOCK)
                WHERE product_id = ?
                """,
                product_id,
            ).fetchone()

            if row is None:
                raise ValueError("Urun bulunamadi!")

            name, price, cost_price, stock, is_active = row

            if not is_active:
                raise ValueError("Arsivlenmis urun satilamaz!")

            if amount > stock:
                raise ValueError(f"Yetersiz stok! Mevcut stok: {stock}")

            unit_price = Decimal(str(price))
            unit_cost = Decimal(str(cost_price or 0))
            total_price = (unit_price * amount).quantize(Decimal("0.01"))
            profit = ((unit_price - unit_cost) * amount).quantize(Decimal("0.01"))

            cursor.execute(
                """
                UPDATE dbo.Products
                SET stock = stock - ?
                WHERE product_id = ?
                """,
                amount,
                product_id,
            )

            cursor.execute(
                """
                INSERT INTO dbo.Sales
                (
                    product_id,
                    product_name,
                    quantity,
                    unit_price,
                    unit_cost,
                    total_price,
                    profit
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    product_id,
                    name,
                    amount,
                    unit_price,
                    unit_cost,
                    total_price,
                    profit,
                ),
            )

            connection.commit()
            log_audit(
                "SALE",
                "Sale",
                f"{name} x{amount} satildi. Tutar: {total_price} TL, Net Kar: {profit} TL",
                actor=actor,
            )

            print("Satis basarili!")
            print(f"Urun: {name} | Adet: {amount} | Toplam: {total_price:.2f} TL | Kar: {profit:.2f} TL | Kalan stok: {stock - amount}")

        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def get_stock_forecasts(self):
        """Son 30 gunluk satis hizina gore urunlerin tahmini stok tukenme suresini hesaplar."""
        connection = get_connection()
        try:
            cursor = connection.cursor()
            rows = cursor.execute("""
                SELECT
                    p.product_id,
                    p.name,
                    p.category,
                    p.stock,
                    COALESCE(SUM(s.quantity), 0) AS sold_30d
                FROM dbo.Products p
                LEFT JOIN dbo.Sales s
                    ON p.product_id = s.product_id
                    AND s.sale_date >= DATEADD(DAY, -30, GETDATE())
                WHERE p.is_active = 1
                GROUP BY p.product_id, p.name, p.category, p.stock
                ORDER BY p.stock ASC
            """).fetchall()

            forecasts = []
            for row in rows:
                pid, name, category, stock, sold_30d = row
                daily_velocity = round(sold_30d / 30.0, 2)
                if daily_velocity > 0:
                    days_left = round(stock / daily_velocity, 1)
                else:
                    days_left = None

                forecasts.append({
                    "product_id": pid,
                    "name": name,
                    "category": category,
                    "stock": stock,
                    "sold_30d": sold_30d,
                    "daily_velocity": daily_velocity,
                    "days_left": days_left,
                })
            return forecasts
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
                    profit,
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
                    f"Satis ID: {row[0]} | Urun: {row[1]} | Miktar: {row[2]} | "
                    f"Birim: {row[3]:.2f} TL | Toplam: {row[4]:.2f} TL | "
                    f"Kar: {row[5]:.2f} TL | Tarih: {row[6]}"
                )
        finally:
            connection.close()

    def show_low_stock(self):
        connection = get_connection()
        try:
            cursor = connection.cursor()
            rows = cursor.execute(
                """
                SELECT product_id, name, category, price, stock
                FROM dbo.Products
                WHERE is_active = 1 AND stock <= ?
                ORDER BY stock ASC
                """,
                self.LOW_STOCK_LIMIT,
            ).fetchall()

            print(f"\n--- KRITIK STOK RAPORU (Sinir: {self.LOW_STOCK_LIMIT}) ---")
            if not rows:
                print("Kritik seviyede urun bulunmuyor.")
                return

            for row in rows:
                print(
                    f"UYARI! ID: {row[0]} | [{row[2]}] {row[1]} | "
                    f"Stok: {row[4]} | Fiyat: {row[3]:.2f} TL"
                )
        finally:
            connection.close()

    def show_sales_report(self):
        connection = get_connection()
        try:
            cursor = connection.cursor()
            row = cursor.execute("""
                SELECT
                    COUNT(*) AS sale_count,
                    COALESCE(SUM(quantity), 0) AS total_quantity,
                    COALESCE(SUM(total_price), 0) AS total_revenue,
                    COALESCE(SUM(profit), 0) AS total_profit,
                    COALESCE(
                        SUM(
                            CASE
                                WHEN CAST(sale_date AS DATE) = CAST(GETDATE() AS DATE)
                                THEN total_price
                                ELSE 0
                            END
                        ), 0
                    ) AS today_revenue
                FROM dbo.Sales
            """).fetchone()

            print("\n--- GENEL SATIS VE KAR RAPORU ---")
            print(f"Satis islem sayisi: {row[0]}")
            print(f"Satilan toplam urun adedi: {row[1]}")
            print(f"Toplam ciro: {row[2]:.2f} TL")
            print(f"Toplam net kar: {row[3]:.2f} TL")
            print(f"Bugunku ciro: {row[4]:.2f} TL")
        finally:
            connection.close()

    def show_top_products(self):
        connection = get_connection()
        try:
            cursor = connection.cursor()
            rows = cursor.execute("""
                SELECT
                    product_name,
                    SUM(quantity) AS total_quantity,
                    SUM(total_price) AS total_revenue,
                    SUM(profit) AS total_profit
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
                    f"{index}. {row[0]} | Satilan adet: {row[1]} | "
                    f"Ciro: {row[2]:.2f} TL | Net Kar: {row[3]:.2f} TL"
                )
        finally:
            connection.close()