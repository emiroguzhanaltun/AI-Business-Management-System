from decimal import Decimal
from database import get_connection, log_audit
from models.product import Product


class ProductManager:

    @property
    def products(self):
        return self.get_products(include_inactive=False)

    def get_products(self, include_inactive: bool = False):
        connection = get_connection()
        try:
            cursor = connection.cursor()
            query = """
                SELECT product_id, name, price, stock, category, cost_price,
                       COALESCE(min_stock, 5) AS min_stock, is_active
                FROM dbo.Products
            """
            if not include_inactive:
                query += " WHERE is_active = 1"
            query += " ORDER BY product_id"

            rows = cursor.execute(query).fetchall()
            return [
                Product(row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7])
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
        min_stock=5,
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
            min_stock=min_stock,
        )
        connection = get_connection()

        try:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO dbo.Products (name, category, price, cost_price, stock, min_stock, is_active)
                VALUES (?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    product.name,
                    product.category,
                    product.price,
                    product.cost_price,
                    product.stock,
                    product.min_stock,
                ),
            )
            connection.commit()
            log_audit(
                "CREATE",
                "Product",
                f"{product.name} ({product.category}) eklendi. Fiyat: {product.price} TL, Stok: {product.stock}",
                actor=actor,
            )
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def list_products(self):
        products = self.products
        if not products:
            print("Kayitli urun bulunamadi.")
            return []
        print("\n--- URUN LISTESI ---")
        for product in products:
            product.show_info()
        return products

    def find_product(self, product_id):
        connection = get_connection()
        try:
            cursor = connection.cursor()
            row = cursor.execute(
                """
                SELECT product_id, name, price, stock, category, cost_price,
                       COALESCE(min_stock, 5) AS min_stock, is_active
                FROM dbo.Products
                WHERE product_id = ?
                """,
                product_id,
            ).fetchone()

            if row is None:
                return None

            return Product(row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7])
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
        min_stock=None,
        actor="system",
    ):
        product = self.find_product(product_id)
        if product is None:
            raise ValueError("Urun bulunamadi!")

        product.update(
            name,
            price,
            stock,
            category=category,
            cost_price=cost_price,
            min_stock=min_stock,
        )
        connection = get_connection()

        try:
            cursor = connection.cursor()
            cursor.execute(
                """
                UPDATE dbo.Products
                SET name = ?, category = ?, price = ?, cost_price = ?, stock = ?, min_stock = ?
                WHERE product_id = ?
                """,
                (
                    product.name,
                    product.category,
                    product.price,
                    product.cost_price,
                    product.stock,
                    product.min_stock,
                    product_id,
                ),
            )
            connection.commit()
            log_audit(
                "UPDATE",
                "Product",
                f"ID #{product_id} ({product.name}) guncellendi. Fiyat: {product.price} TL, Stok: {product.stock}, Esik: {product.min_stock}",
                actor=actor,
            )
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def delete_product(self, product_id, actor="system"):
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
                    f"ID #{product_id} ({product.name}) satis gecmisi ({sale_count}) nedeniyle arsivlendi.",
                    actor=actor,
                )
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
                "UPDATE dbo.Products SET stock = stock - ? WHERE product_id = ?",
                amount,
                product_id,
            )

            cursor.execute(
                """
                INSERT INTO dbo.Sales
                (product_id, product_name, quantity, unit_price, unit_cost, total_price, profit)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (product_id, name, amount, unit_price, unit_cost, total_price, profit),
            )

            connection.commit()
            log_audit(
                "SALE",
                "Sale",
                f"{name} x{amount} satildi. Tutar: {total_price} TL, Net Kar: {profit} TL",
                actor=actor,
            )
            return {
                "product_name": name,
                "quantity": amount,
                "total_price": total_price,
                "profit": profit,
                "remaining_stock": stock - amount,
            }

        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    # =================================================================
    # TEKILLESTIRILMIS RAPOR METOTLARI (VERI DONDURUR)
    # =================================================================

    def get_sales_summary(self) -> dict:
        connection = get_connection()
        try:
            cursor = connection.cursor()
            row = cursor.execute("""
                SELECT
                    COUNT(*) AS sale_count,
                    COALESCE(SUM(quantity), 0) AS total_quantity,
                    COALESCE(SUM(total_price), 0) AS total_revenue,
                    COALESCE(SUM(profit), 0) AS total_profit,
                    COALESCE(SUM(CASE WHEN CAST(sale_date AS DATE) = CAST(GETDATE() AS DATE)
                                      THEN total_price ELSE 0 END), 0) AS today_revenue,
                    COALESCE(SUM(CASE WHEN CAST(sale_date AS DATE) = CAST(GETDATE() AS DATE)
                                      THEN profit ELSE 0 END), 0) AS today_profit
                FROM dbo.Sales
            """).fetchone()

            return {
                "sale_count": row[0],
                "total_quantity": row[1],
                "total_revenue": Decimal(str(row[2])).quantize(Decimal("0.01")),
                "total_profit": Decimal(str(row[3])).quantize(Decimal("0.01")),
                "today_revenue": Decimal(str(row[4])).quantize(Decimal("0.01")),
                "today_profit": Decimal(str(row[5])).quantize(Decimal("0.01")),
            }
        finally:
            connection.close()

    def get_low_stock_products(self) -> list[dict]:
        connection = get_connection()
        try:
            cursor = connection.cursor()
            rows = cursor.execute("""
                SELECT product_id, name, category, price, stock, COALESCE(min_stock, 5) AS min_stock
                FROM dbo.Products
                WHERE is_active = 1 AND stock <= COALESCE(min_stock, 5)
                ORDER BY stock ASC
            """).fetchall()
            return [
                {
                    "product_id": r[0],
                    "name": r[1],
                    "category": r[2],
                    "price": r[3],
                    "stock": r[4],
                    "min_stock": r[5],
                }
                for r in rows
            ]
        finally:
            connection.close()

    def get_stock_forecasts(self) -> list[dict]:
        connection = get_connection()
        try:
            cursor = connection.cursor()
            rows = cursor.execute("""
                SELECT
                    p.product_id,
                    p.name,
                    p.category,
                    p.stock,
                    COALESCE(p.min_stock, 5) AS min_stock,
                    COALESCE(SUM(s.quantity), 0) AS sold_30d
                FROM dbo.Products p
                LEFT JOIN dbo.Sales s
                    ON p.product_id = s.product_id
                    AND s.sale_date >= DATEADD(DAY, -30, GETDATE())
                WHERE p.is_active = 1
                GROUP BY p.product_id, p.name, p.category, p.stock, p.min_stock
                ORDER BY p.stock ASC
            """).fetchall()

            forecasts = []
            for r in rows:
                daily_velocity = round(r[5] / 30.0, 2)
                days_left = round(r[3] / daily_velocity, 1) if daily_velocity > 0 else None
                forecasts.append({
                    "product_id": r[0],
                    "name": r[1],
                    "category": r[2],
                    "stock": r[3],
                    "min_stock": r[4],
                    "sold_30d": r[5],
                    "daily_velocity": daily_velocity,
                    "days_left": days_left,
                })
            return forecasts
        finally:
            connection.close()

    def get_top_products(self, limit: int = 10) -> list[dict]:
        connection = get_connection()
        try:
            cursor = connection.cursor()
            rows = cursor.execute(
                f"""
                SELECT TOP ({int(limit)})
                    product_name,
                    SUM(quantity) AS total_quantity,
                    SUM(total_price) AS total_revenue,
                    SUM(profit) AS total_profit
                FROM dbo.Sales
                GROUP BY product_name
                ORDER BY total_quantity DESC, total_revenue DESC
                """
            ).fetchall()
            return [
                {
                    "product_name": r[0],
                    "total_quantity": r[1],
                    "total_revenue": r[2],
                    "total_profit": r[3],
                }
                for r in rows
            ]
        finally:
            connection.close()

    def get_recent_sales(self, limit: int = 15) -> list[dict]:
        connection = get_connection()
        try:
            cursor = connection.cursor()
            rows = cursor.execute(
                f"""
                SELECT TOP ({int(limit)})
                    sale_id, product_name, quantity, unit_price, total_price, profit, sale_date
                FROM dbo.Sales
                ORDER BY sale_date DESC, sale_id DESC
                """
            ).fetchall()
            return [
                {
                    "sale_id": r[0],
                    "product_name": r[1],
                    "quantity": r[2],
                    "unit_price": r[3],
                    "total_price": r[4],
                    "profit": r[5],
                    "sale_date": r[6],
                }
                for r in rows
            ]
        finally:
            connection.close()

    # CLI Geriye Donuk Uyumluluk Yardimcilari
    def list_sales(self):
        rows = self.get_recent_sales(limit=50)
        if not rows:
            print("Henuz satis kaydi bulunmuyor.")
            return []
        print("\n--- SATIS GECMISI ---")
        for r in rows:
            print(
                f"Satis ID: {r['sale_id']} | Urun: {r['product_name']} | Miktar: {r['quantity']} | "
                f"Birim: {r['unit_price']:.2f} TL | Toplam: {r['total_price']:.2f} TL | "
                f"Kar: {r['profit']:.2f} TL | Tarih: {r['sale_date']}"
            )
        return rows

    def show_low_stock(self):
        rows = self.get_low_stock_products()
        print("\n--- KRITIK STOK RAPORU ---")
        if not rows:
            print("Kritik seviyede urun bulunmuyor.")
            return []
        for r in rows:
            print(f"UYARI! ID: {r['product_id']} | [{r['category']}] {r['name']} | Stok: {r['stock']} (Esik: {r['min_stock']})")
        return rows

    def show_sales_report(self):
        s = self.get_sales_summary()
        print("\n--- GENEL SATIS VE KAR RAPORU ---")
        print(f"Satis islem sayisi: {s['sale_count']}")
        print(f"Satilan toplam urun adedi: {s['total_quantity']}")
        print(f"Toplam ciro: {s['total_revenue']:.2f} TL")
        print(f"Toplam net kar: {s['total_profit']:.2f} TL")
        print(f"Bugunku ciro: {s['today_revenue']:.2f} TL")
        return s

    def show_top_products(self):
        rows = self.get_top_products()
        print("\n--- EN COK SATILAN URUNLER ---")
        if not rows:
            print("Rapor icin satis kaydi bulunmuyor.")
            return []
        for idx, r in enumerate(rows, start=1):
            print(f"{idx}. {r['product_name']} | Adet: {r['total_quantity']} | Ciro: {r['total_revenue']:.2f} TL | Kar: {r['total_profit']:.2f} TL")
        return rows