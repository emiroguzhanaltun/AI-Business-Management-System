import os
import pyodbc
from dotenv import load_dotenv

load_dotenv()


def get_connection(database_override: str | None = None):
    driver = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    server = os.getenv("DB_SERVER", "localhost,1433")
    database = database_override or os.getenv("DB_NAME", "AI_Business_DB")
    username = os.getenv("DB_USER", "sa")
    password = os.getenv("DB_PASSWORD")

    encrypt = os.getenv("DB_ENCRYPT", "yes")
    trust_certificate = os.getenv("DB_TRUST_SERVER_CERTIFICATE", "yes")

    if not password:
        raise RuntimeError(".env dosyasinda DB_PASSWORD tanimlanmamis.")

    def brace(value):
        return "{" + value.replace("}", "}}") + "}"

    connection_string = (
        f"DRIVER={brace(driver)};"
        f"SERVER={brace(server)};"
        f"DATABASE={brace(database)};"
        f"UID={brace(username)};"
        f"PWD={brace(password)};"
        f"Encrypt={encrypt};"
        f"TrustServerCertificate={trust_certificate};"
        "Connection Timeout=5;"
    )

    return pyodbc.connect(connection_string)


def log_audit(action: str, entity: str, details: str = "", actor: str = "system"):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO dbo.AuditLogs (action, entity, details, actor)
            VALUES (?, ?, ?, ?)
            """,
            (action[:50], entity[:80], details[:500], actor[:80]),
        )
        connection.commit()
    except Exception:
        connection.rollback()
    finally:
        connection.close()


def initialize_database():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            IF OBJECT_ID('dbo.Products', 'U') IS NULL
            BEGIN
                CREATE TABLE dbo.Products
                (
                    product_id INT IDENTITY(1,1) PRIMARY KEY,
                    name NVARCHAR(150) NOT NULL,
                    category NVARCHAR(80) NOT NULL DEFAULT N'Genel',
                    price DECIMAL(12,2) NOT NULL,
                    cost_price DECIMAL(12,2) NOT NULL DEFAULT 0,
                    stock INT NOT NULL,
                    min_stock INT NOT NULL DEFAULT 5,
                    is_active BIT NOT NULL DEFAULT 1,
                    created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME(),

                    CONSTRAINT CK_Products_Price CHECK (price >= 0),
                    CONSTRAINT CK_Products_CostPrice CHECK (cost_price >= 0),
                    CONSTRAINT CK_Products_Stock CHECK (stock >= 0),
                    CONSTRAINT CK_Products_MinStock CHECK (min_stock >= 0)
                );
            END;

            IF OBJECT_ID('dbo.Sales', 'U') IS NULL
            BEGIN
                CREATE TABLE dbo.Sales
                (
                    sale_id INT IDENTITY(1,1) PRIMARY KEY,
                    product_id INT NULL,
                    product_name NVARCHAR(150) NOT NULL,
                    quantity INT NOT NULL,
                    unit_price DECIMAL(12,2) NOT NULL,
                    unit_cost DECIMAL(12,2) NOT NULL DEFAULT 0,
                    total_price DECIMAL(14,2) NOT NULL,
                    profit DECIMAL(14,2) NOT NULL DEFAULT 0,
                    sale_date DATETIME2 NOT NULL DEFAULT SYSDATETIME(),

                    CONSTRAINT CK_Sales_Quantity CHECK (quantity > 0),
                    CONSTRAINT CK_Sales_UnitPrice CHECK (unit_price >= 0),
                    CONSTRAINT CK_Sales_TotalPrice CHECK (total_price >= 0),

                    CONSTRAINT FK_Sales_Products
                        FOREIGN KEY (product_id)
                        REFERENCES dbo.Products(product_id)
                        ON DELETE SET NULL
                );
            END;

            IF OBJECT_ID('dbo.AuditLogs', 'U') IS NULL
            BEGIN
                CREATE TABLE dbo.AuditLogs
                (
                    log_id INT IDENTITY(1,1) PRIMARY KEY,
                    action NVARCHAR(50) NOT NULL,
                    entity NVARCHAR(80) NOT NULL,
                    details NVARCHAR(500) NULL,
                    actor NVARCHAR(80) NOT NULL DEFAULT N'system',
                    created_at DATETIME2 NOT NULL DEFAULT SYSDATETIME()
                );
            END;
        """)

        # Mevcut tablolar icin veri kayipsiz migration
        cursor.execute("""
            IF COL_LENGTH('dbo.Products', 'category') IS NULL
                ALTER TABLE dbo.Products ADD category NVARCHAR(80) NOT NULL CONSTRAINT DF_Products_Category DEFAULT N'Genel';

            IF COL_LENGTH('dbo.Products', 'cost_price') IS NULL
                ALTER TABLE dbo.Products ADD cost_price DECIMAL(12,2) NOT NULL CONSTRAINT DF_Products_CostPrice DEFAULT 0;

            IF COL_LENGTH('dbo.Products', 'min_stock') IS NULL
                ALTER TABLE dbo.Products ADD min_stock INT NOT NULL CONSTRAINT DF_Products_MinStock DEFAULT 5;

            IF COL_LENGTH('dbo.Products', 'is_active') IS NULL
                ALTER TABLE dbo.Products ADD is_active BIT NOT NULL CONSTRAINT DF_Products_IsActive DEFAULT 1;

            IF COL_LENGTH('dbo.Products', 'created_at') IS NULL
                ALTER TABLE dbo.Products ADD created_at DATETIME2 NOT NULL CONSTRAINT DF_Products_CreatedAt DEFAULT SYSDATETIME();

            IF COL_LENGTH('dbo.Sales', 'unit_cost') IS NULL
                ALTER TABLE dbo.Sales ADD unit_cost DECIMAL(12,2) NOT NULL CONSTRAINT DF_Sales_UnitCost DEFAULT 0;

            IF COL_LENGTH('dbo.Sales', 'profit') IS NULL
                ALTER TABLE dbo.Sales ADD profit DECIMAL(14,2) NOT NULL CONSTRAINT DF_Sales_Profit DEFAULT 0;
        """)

        cursor.execute("""
            IF EXISTS (
                SELECT 1
                FROM sys.foreign_keys
                WHERE name = 'FK_Sales_Products'
                  AND delete_referential_action_desc <> 'SET_NULL'
            )
            BEGIN
                ALTER TABLE dbo.Sales DROP CONSTRAINT FK_Sales_Products;
                ALTER TABLE dbo.Sales
                    ADD CONSTRAINT FK_Sales_Products
                    FOREIGN KEY (product_id)
                    REFERENCES dbo.Products(product_id)
                    ON DELETE SET NULL;
            END;
        """)

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()