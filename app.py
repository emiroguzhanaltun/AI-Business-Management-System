import csv
import io
import os
from urllib.parse import quote

from dotenv import load_dotenv
from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from ai_assistant import AIAssistant
from database import get_connection, initialize_database, log_audit
from models.product_manager import ProductManager

load_dotenv()

APP_USER = os.getenv("APP_USER", "admin")
APP_PASSWORD = os.getenv("APP_PASSWORD", "admin123")
APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "change-this-secret-key-in-env")

app = FastAPI(title="AI Business Management System V2")
app.add_middleware(SessionMiddleware, secret_key=APP_SECRET_KEY)

templates = Jinja2Templates(directory="templates")
manager = ProductManager()
ai_assistant = AIAssistant()


@app.on_event("startup")
def on_startup():
    initialize_database()


def get_current_user(request: Request):
    return request.session.get("user")


def redirect_with_notice(message: str = "", error: str = ""):
    if error:
        return RedirectResponse("/?error=" + quote(str(error)), status_code=303)
    return RedirectResponse("/?message=" + quote(str(message)), status_code=303)


# --- OTURUM ACMA / KAPATMA ---

@app.get("/login")
def login_page(request: Request, error: str = ""):
    if get_current_user(request):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"request": request, "error": error},
    )


@app.post("/login")
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    if username == APP_USER and password == APP_PASSWORD:
        request.session["user"] = username
        log_audit("LOGIN", "Auth", "Yonetici oturum acti.", actor=username)
        return RedirectResponse("/", status_code=303)

    return RedirectResponse("/login?error=" + quote("Hatali kullanici adi veya sifre!"), status_code=303)


@app.get("/logout")
def logout(request: Request):
    user = get_current_user(request) or "unknown"
    log_audit("LOGOUT", "Auth", "Oturum kapatildi.", actor=user)
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# --- ANA DASHBOARD ---

@app.get("/")
def dashboard(
    request: Request,
    message: str = "",
    error: str = "",
    ai_answer: str = "",
    ai_sql: str = "",
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    all_products = manager.get_products(include_inactive=True)
    active_products = [p for p in all_products if p.is_active]
    archived_products = [p for p in all_products if not p.is_active]
    forecasts = manager.get_stock_forecasts()

    connection = get_connection()
    try:
        cursor = connection.cursor()

        summary = cursor.execute("""
            SELECT
                COUNT(*),
                COALESCE(SUM(quantity), 0),
                COALESCE(SUM(total_price), 0),
                COALESCE(SUM(profit), 0),
                COALESCE(SUM(CASE WHEN CAST(sale_date AS DATE) = CAST(GETDATE() AS DATE)
                                  THEN total_price ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN CAST(sale_date AS DATE) = CAST(GETDATE() AS DATE)
                                  THEN profit ELSE 0 END), 0)
            FROM dbo.Sales
        """).fetchone()

        sales = cursor.execute("""
            SELECT TOP 15
                sale_id, product_name, quantity, unit_price,
                total_price, profit, sale_date
            FROM dbo.Sales
            ORDER BY sale_date DESC, sale_id DESC
        """).fetchall()

        low_stock = cursor.execute(
            """
            SELECT product_id, name, category, stock
            FROM dbo.Products
            WHERE is_active = 1 AND stock <= ?
            ORDER BY stock ASC
            """,
            manager.LOW_STOCK_LIMIT,
        ).fetchall()

        # Grafik 1: Son 7 gunluk ciro ve kar trendi
        daily_rows = cursor.execute("""
            SELECT
                FORMAT(CAST(sale_date AS DATE), 'dd.MM') AS day_label,
                CAST(sale_date AS DATE) AS raw_day,
                COALESCE(SUM(total_price), 0) AS rev,
                COALESCE(SUM(profit), 0) AS prof
            FROM dbo.Sales
            WHERE sale_date >= DATEADD(DAY, -7, GETDATE())
            GROUP BY CAST(sale_date AS DATE)
            ORDER BY raw_day ASC
        """).fetchall()

        # Grafik 2: En cok ciro yapan ilk 5 urun
        top_rows = cursor.execute("""
            SELECT TOP 5
                product_name,
                COALESCE(SUM(total_price), 0) AS rev
            FROM dbo.Sales
            GROUP BY product_name
            ORDER BY rev DESC
        """).fetchall()

        # Son 12 Denetim Kaydi
        audit_logs = cursor.execute("""
            SELECT TOP 12 action, entity, details, actor, created_at
            FROM dbo.AuditLogs
            ORDER BY log_id DESC
        """).fetchall()

    finally:
        connection.close()

    chart_daily_labels = [r[0] for r in daily_rows]
    chart_daily_revenue = [float(r[2]) for r in daily_rows]
    chart_daily_profit = [float(r[3]) for r in daily_rows]

    chart_top_labels = [r[0] for r in top_rows]
    chart_top_values = [float(r[1]) for r in top_rows]

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "request": request,
            "user": user,
            "products": active_products,
            "archived_products": archived_products,
            "forecasts": forecasts,
            "sales": sales,
            "sale_count": summary[0],
            "total_quantity": summary[1],
            "total_revenue": summary[2],
            "total_profit": summary[3],
            "today_revenue": summary[4],
            "today_profit": summary[5],
            "low_stock": low_stock,
            "audit_logs": audit_logs,
            "chart_daily_labels": chart_daily_labels,
            "chart_daily_revenue": chart_daily_revenue,
            "chart_daily_profit": chart_daily_profit,
            "chart_top_labels": chart_top_labels,
            "chart_top_values": chart_top_values,
            "message": message,
            "error": error,
            "ai_answer": ai_answer,
            "ai_sql": ai_sql,
        },
    )


# --- URUN ISLEMLERI ---

@app.post("/products/add")
def add_product(
    request: Request,
    name: str = Form(...),
    category: str = Form("Genel"),
    price: float = Form(...),
    cost_price: float = Form(0),
    stock: int = Form(...),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    try:
        manager.add_product(name, price, stock, category=category, cost_price=cost_price, actor=user)
        return redirect_with_notice("Ürün eklendi.")
    except Exception as exc:
        return redirect_with_notice(error=exc)


@app.post("/products/update")
def update_product(
    request: Request,
    product_id: int = Form(...),
    name: str = Form(""),
    category: str = Form(""),
    price: str = Form(""),
    cost_price: str = Form(""),
    stock: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    try:
        manager.update_product(
            product_id,
            name=name or None,
            price=float(price) if price.strip() else None,
            stock=int(stock) if stock.strip() else None,
            category=category or None,
            cost_price=float(cost_price) if cost_price.strip() else None,
            actor=user,
        )
        return redirect_with_notice("Ürün güncellendi.")
    except Exception as exc:
        return redirect_with_notice(error=exc)


@app.post("/products/delete")
def delete_product(request: Request, product_id: int = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    try:
        result = manager.delete_product(product_id, actor=user)
        if result == "archived":
            return redirect_with_notice("Satış geçmişi olduğu için ürün arşivlendi (pasife alındı).")
        return redirect_with_notice("Ürün kalıcı olarak silindi.")
    except Exception as exc:
        return redirect_with_notice(error=exc)


@app.post("/products/restore")
def restore_product(request: Request, product_id: int = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    try:
        manager.restore_product(product_id, actor=user)
        return redirect_with_notice("Ürün arşivden geri yüklendi.")
    except Exception as exc:
        return redirect_with_notice(error=exc)


# --- SATIS VE RAPOR DISA AKTARMA ---

@app.post("/sales")
def sell_product(
    request: Request,
    product_id: int = Form(...),
    quantity: int = Form(...),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    try:
        manager.sell_product(product_id, quantity, actor=user)
        return redirect_with_notice("Satış başarıyla kaydedildi.")
    except Exception as exc:
        return redirect_with_notice(error=exc)


@app.get("/export/sales.csv")
def export_sales_csv(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    connection = get_connection()
    try:
        cursor = connection.cursor()
        rows = cursor.execute("""
            SELECT sale_id, product_name, quantity, unit_price, unit_cost, total_price, profit, sale_date
            FROM dbo.Sales
            ORDER BY sale_date DESC, sale_id DESC
        """).fetchall()
    finally:
        connection.close()

    output = io.StringIO()
    output.write("\ufeff")  # Turkce Excel UTF-8 BOM
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Satis ID", "Urun Adi", "Adet", "Birim Satis (TL)", "Birim Maliyet (TL)", "Toplam Tutar (TL)", "Net Kar (TL)", "Tarih"])
    for r in rows:
        writer.writerow([
            r[0],
            r[1],
            r[2],
            f"{r[3]:.2f}",
            f"{r[4]:.2f}",
            f"{r[5]:.2f}",
            f"{r[6]:.2f}",
            r[7].strftime("%Y-%m-%d %H:%M:%S"),
        ])

    log_audit("EXPORT", "SalesCSV", f"{len(rows)} satis kaydi CSV olarak indirildi.", actor=user)
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=satis_raporu.csv"},
    )


# --- AI ISLETME ASISTANI ---

@app.post("/assistant")
def ask_assistant(request: Request, question: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    try:
        result = ai_assistant.ask_detailed(question, actor=user)
        url = "/?ai_answer=" + quote(str(result["answer"]))
        if result.get("sql"):
            url += "&ai_sql=" + quote(str(result["sql"]))
        return RedirectResponse(url + "#assistant", status_code=303)
    except Exception as exc:
        return redirect_with_notice(error="AI asistan hatası: " + str(exc))