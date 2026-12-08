from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from urllib.parse import quote

from ai_assistant import AIAssistant
from database import get_connection
from models.product_manager import ProductManager


app = FastAPI(title="AI Business Management System")
templates = Jinja2Templates(directory="templates")
manager = ProductManager()
ai_assistant = AIAssistant()


@app.get("/")

def dashboard(request: Request, message: str = "", error: str = "", ai_answer: str = ""):
    products = manager.products

    connection = get_connection()
    try:
        cursor = connection.cursor()

        summary = cursor.execute("""
            SELECT COUNT(*), COALESCE(SUM(quantity),0),
                   COALESCE(SUM(total_price),0),
                   COALESCE(SUM(CASE WHEN CAST(sale_date AS DATE)=CAST(GETDATE() AS DATE)
                                     THEN total_price ELSE 0 END),0)
            FROM dbo.Sales
        """).fetchone()

        total_sales = summary[0]
        total_quantity = summary[1]
        total_revenue = summary[2]
        today_revenue = summary[3]

        sales = cursor.execute("""
            SELECT TOP 10 sale_id, product_name, quantity, unit_price,
                   total_price, sale_date
            FROM dbo.Sales ORDER BY sale_date DESC, sale_id DESC
        """).fetchall()

        low_stock = cursor.execute("""
            SELECT product_id, name, stock FROM dbo.Products
            WHERE stock <= ? ORDER BY stock
        """, manager.LOW_STOCK_LIMIT).fetchall()

    finally:
        connection.close()

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "request": request,
            "products": products,
            "sales": sales,
            "total_revenue": total_revenue,
            "sale_count": total_sales,
            "total_quantity": total_quantity,
            "today_revenue": today_revenue,
            "low_stock": low_stock,
            "message": message,
            "error": error,
            "ai_answer": ai_answer,
        }
    )
def redirect(message="", error=""):
    if error:
        return RedirectResponse(
            "/?error=" + quote(str(error)),
            status_code=303
        )

    return RedirectResponse(
        "/?message=" + quote(str(message)),
        status_code=303
    )


@app.post("/products/add")
def add_product(
    name: str = Form(...),
    price: float = Form(...),
    stock: int = Form(...)
):
    try:
        manager.add_product(name, price, stock)
        return redirect("Ürün eklendi.")
    except Exception as exc:
        return redirect(error=exc)


@app.post("/products/update")
def update_product(
    product_id: int = Form(...),
    name: str = Form(""),
    price: str = Form(""),
    stock: str = Form("")
):
    try:
        manager.update_product(
            product_id,
            name or None,
            float(price) if price.strip() else None,
            int(stock) if stock.strip() else None
        )
        return redirect("Ürün güncellendi.")
    except Exception as exc:
        return redirect(error=exc)


@app.post("/products/delete")
def delete_product(product_id: int = Form(...)):
    try:
        manager.delete_product(product_id)
        return redirect("Ürün silindi.")
    except Exception as exc:
        return redirect(error=exc)

    
@app.post("/sales")
def sell_product(
    product_id: int = Form(...),
    quantity: int = Form(...)
):
    try:
        manager.sell_product(product_id, quantity)
        return redirect("Satış tamamlandı.")
    except Exception as exc:
        return redirect(error=exc)


@app.post("/assistant")
def ask_assistant(question: str = Form(...)):
    try:
        answer = ai_assistant.ask(question)
        return RedirectResponse(
            "/?ai_answer=" + quote(str(answer or "Yanıt alınamadı.")),
            status_code=303
        )
    except Exception as exc:
        return redirect(error="AI asistan hatası: " + str(exc))