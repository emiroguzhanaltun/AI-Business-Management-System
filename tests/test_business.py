import os
from decimal import Decimal
import pytest

# Testler baslamadan once hedef veritabanini izole test DB olarak ayarla
TEST_DB_NAME = "AI_Business_Test_DB"
os.environ["DB_NAME"] = TEST_DB_NAME

from database import get_connection, initialize_database
from models.product import Product
from models.product_manager import ProductManager
from ai_assistant import tool_satis_ozeti, tool_kritik_stok, tool_urun_ara


def _ensure_test_database_exists():
    conn = get_connection(database_override="master")
    conn.autocommit = True
    try:
        cursor = conn.cursor()
        cursor.execute(f"""
            IF DB_ID(N'{TEST_DB_NAME}') IS NULL
                CREATE DATABASE [{TEST_DB_NAME}];
        """)
    finally:
        conn.close()


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    _ensure_test_database_exists()
    initialize_database()
    yield


@pytest.fixture(autouse=True)
def clean_tables():
    conn = get_connection(database_override=TEST_DB_NAME)
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM dbo.Sales;")
        cursor.execute("DELETE FROM dbo.Products;")
        cursor.execute("DELETE FROM dbo.AuditLogs;")
        conn.commit()
    finally:
        conn.close()


# =====================================================================
# 1. PRODUCT MODELI (NORMAL, SINIR VE HATALI GIRDI TESTLERI)
# =====================================================================

def test_product_normal_creation_and_profit_calculation():
    p = Product(1, "Laptop", 25000, 10, category="Elektronik", cost_price=20000, min_stock=3)
    assert p.price == Decimal("25000.00")
    assert p.cost_price == Decimal("20000.00")
    assert p.unit_profit == Decimal("5000.00")
    assert p.margin_percent == 20.0
    assert p.is_low_stock is False


def test_product_boundary_zero_price_and_low_stock_threshold():
    p = Product(2, "Promosyon Kalem", 0, 5, min_stock=5)
    assert p.price == Decimal("0.00")
    assert p.margin_percent == 0.0
    assert p.is_low_stock is True  # stock == min_stock sinir durumu


def test_product_invalid_negative_values():
    with pytest.raises(ValueError):
        Product(1, "Hatali Urun", -10, 5)

    with pytest.raises(ValueError):
        Product(1, "Hatali Maliyet", 100, 5, cost_price=-1)

    with pytest.raises(ValueError):
        Product(1, "Hatali Stok", 100, -1)

    with pytest.raises(ValueError):
        Product(1, "Hatali Esik", 100, 5, min_stock=-2)


def test_product_decrease_stock_validation():
    p = Product(1, "Mouse", 500, 4)
    p.decrease_stock(4)  # Sinir: tamami satilabilir
    assert p.stock == 0

    with pytest.raises(ValueError):
        p.decrease_stock(1)  # Stok 0 iken satis

    with pytest.raises(ValueError):
        p.decrease_stock(0)  # Sifir adet satis


# =====================================================================
# 2. PRODUCT MANAGER & VERITABANI TUTARLILIK TESTLERI
# =====================================================================

def test_crud_and_sale_consistency():
    pm = ProductManager()
    pm.add_product("Mekanik Klavye", 1500, 10, category="Donanim", cost_price=1000, min_stock=3)

    products = pm.products
    assert len(products) == 1
    prod = products[0]
    assert prod.name == "Mekanik Klavye"

    # Satis yap (3 adet)
    sale = pm.sell_product(prod.product_id, 3)
    assert sale["total_price"] == Decimal("4500.00")
    assert sale["profit"] == Decimal("1500.00")
    assert sale["remaining_stock"] == 7

    # Rapor ve arac sonuclariyla tutarlilik kontrolu
    summary = pm.get_sales_summary()
    assert summary["sale_count"] == 1
    assert summary["total_quantity"] == 3
    assert summary["total_revenue"] == Decimal("4500.00")
    assert summary["total_profit"] == Decimal("1500.00")

    tool_summary = tool_satis_ozeti()
    assert tool_summary["toplam_ciro_tl"] == 4500.0


def test_oversell_and_nonexistent_product_rollback():
    pm = ProductManager()
    pm.add_product("Monitor", 6000, 2)
    prod = pm.products[0]

    # Stoktan fazla satis engellenmeli ve stok degismemeli
    with pytest.raises(ValueError):
        pm.sell_product(prod.product_id, 5)

    assert pm.find_product(prod.product_id).stock == 2
    assert pm.get_sales_summary()["sale_count"] == 0

    # Olmayan urun satisi
    with pytest.raises(ValueError):
        pm.sell_product(999999, 1)


def test_soft_delete_preserves_sales_history():
    pm = ProductManager()
    pm.add_product("Kulaklik", 800, 5, cost_price=500)
    prod = pm.products[0]

    pm.sell_product(prod.product_id, 2)

    # Satis kaydi olan urun silindiginde arsivlenmeli (soft delete)
    status = pm.delete_product(prod.product_id)
    assert status == "archived"
    assert len(pm.products) == 0  # Aktif listeden dustu

    # Satis gecmisi ve ciro korunmali
    summary = pm.get_sales_summary()
    assert summary["sale_count"] == 1
    assert summary["total_revenue"] == Decimal("1600.00")

    # Arsivlenmis urunun satisi engellenmeli
    with pytest.raises(ValueError):
        pm.sell_product(prod.product_id, 1)

    # Geri yukleme sonrasi tekrar aktif olmali
    pm.restore_product(prod.product_id)
    assert len(pm.products) == 1


def test_delete_product_without_sales_hard_deletes():
    pm = ProductManager()
    pm.add_product("Satilmamis Urun", 100, 10)
    prod = pm.products[0]

    status = pm.delete_product(prod.product_id)
    assert status == "deleted"
    assert pm.find_product(prod.product_id) is None


def test_readonly_tools_critical_stock_and_search():
    pm = ProductManager()
    pm.add_product("USB Kablo", 100, 2, category="Aksesuar", min_stock=5)
    pm.add_product("SSD 1TB", 2500, 20, category="Depolama", min_stock=5)

    kritik = tool_kritik_stok()
    assert len(kritik) == 1
    assert kritik[0]["name"] == "USB Kablo"

    arama = tool_urun_ara(ad="SSD")
    assert len(arama) == 1
    assert arama[0]["stock"] == 20