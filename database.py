import os

import pyodbc
from dotenv import load_dotenv


load_dotenv()


def get_connection():
    driver = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    server = os.getenv("DB_SERVER", "localhost,1433")
    database = os.getenv("DB_NAME", "AI_Business_DB")
    username = os.getenv("DB_USER", "sa")
    password = os.getenv("DB_PASSWORD")

    encrypt = os.getenv("DB_ENCRYPT", "yes")
    trust_certificate = os.getenv(
        "DB_TRUST_SERVER_CERTIFICATE",
        "yes"
    )

    if not password:
        raise RuntimeError(
            ".env dosyasinda DB_PASSWORD tanimlanmamis."
        )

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
                    price DECIMAL(12,2) NOT NULL,
                    stock INT NOT NULL,

                    CONSTRAINT CK_Products_Price
                        CHECK (price >= 0),

                    CONSTRAINT CK_Products_Stock
                        CHECK (stock >= 0)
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
                    total_price DECIMAL(14,2) NOT NULL,
                    sale_date DATETIME2 NOT NULL
                        DEFAULT SYSDATETIME(),

                    CONSTRAINT CK_Sales_Quantity
                        CHECK (quantity > 0),

                    CONSTRAINT CK_Sales_UnitPrice
                        CHECK (unit_price >= 0),

                    CONSTRAINT CK_Sales_TotalPrice
                        CHECK (total_price >= 0),

                    CONSTRAINT FK_Sales_Products
                        FOREIGN KEY (product_id)
                        REFERENCES dbo.Products(product_id)
                        ON DELETE SET NULL
                );
            END;
        """)

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()