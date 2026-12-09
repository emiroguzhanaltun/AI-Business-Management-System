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

ADMIN_USER = os.getenv("APP_USER", "admin")
ADMIN_PASSWORD = os.getenv("APP_PASSWORD", "admin123")
STAFF_USER = os.getenv("STAFF_USER", "personel")
STAFF_PASSWORD = os.getenv("STAFF_PASSWORD", "personel123")
APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "change-this-secret-key-in-env")

app = FastAPI(title="AI Business Management System V3")
app.add_middleware(SessionMiddleware, secret_key=APP_SECRET_KEY)

templates = Jinja2Templates(directory="templates")
manager = ProductManager()
ai_assistant = AIAssistant()


@app.on_event("startup")
def on_startup():
    initialize_database()


def get_session_user(request: Request) -> tuple[str | None, str | None]:
    return request.session.get("user"), request.session.get("role")


def flash_redirect(request: Request, message: str = "", error: str = "", anchor: str = ""):
    if message:
        request.session["flash_message"] = str(message)
    if error:
        request.session["flash_error"] = str(error)
    target = "/" + (f"#{anchor}" if anchor else "")
    return RedirectResponse(target, status_code=303)


def require_admin(request: Request):
    user, role = get_session_user(request)
    if not user:
        return None, RedirectResponse("/login", status_code=303)
    if role != "admin":
        log_audit("DENIED", "RBAC", "Yetkisiz yonetici islemi engellendi.", actor=user)
        return None, flash_redirect(request, error="Bu işlem için Yönetici (admin) yetkisi gereklidir.")
    return user, None


# --- OTURUM ACMA / KAPATMA ---

@app.get("/login")
def login_page(request: Request, error: str = ""):
    user, _ = get_session_user(request)
    if user:
        return RedirectResponse("/", status_code=303)
    session_err = request.session.pop("login_error", "")
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"request": request, "error": session_err or error},
    )


@app.post("/login")
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    if username == ADMIN_USER and password == ADMIN_PASSWORD:
        request.session["user"] = username
        request.session["role"] = "admin"
        log_audit("LOGIN", "Auth", "Yonetici (admin) oturum acti.", actor=username)
        return RedirectResponse("/", status_code=303)

    if username == STAFF_USER and password == STAFF_PASSWORD:
        request.session["user"] = username
        request.session["role"] = "staff"
        log_audit("LOGIN", "Auth", "Satis personeli (staff) oturum acti.", actor=username)
        return RedirectResponse("/", status_code=303)

    request.session["login_error"] = "Hatalı kullanıcı adı veya şifre!"
    return RedirectResponse("/login", status_code=303)


@app.get("/logout")
def logout(request: Request):
    user, _ = get_session_user(request)
    if user:
        log_audit("LOGOUT", "Auth", "Oturum kapatildi.", actor=user)
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# --- ANA DASHBOARD ---

@app.get("/")
def dashboard(request: Request):
    user, role = get_session_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)

    # URL yerine session'dan tek kullanimlik okuma
    message = request.session.pop("flash_message", "")
    error = request.session.pop("flash_error", "")
    ai_result = request.session.pop("ai_result", None)

    all_products = manager.get_products(include_inactive=True)
    active_products = [p for p in all_products if p.is_active]
    archived_products = [p for p in all_products if not p.is_active]

    summary = manager.get_sales_summary()
    sales = manager.get_recent_sales(limit=15)
    forecasts = manager.get_stock_forecasts()
    top_products = manager.get_top_products(limit=5)

    connection = get_connection()
    try:
        cursor = connection.cursor()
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

        audit_logs = cursor.execute("""
            SELECT TOP 12 action, entity, details, actor, created_at
            FROM dbo.AuditLogs
            ORDER BY log_id DESC
        """).fetchall()
    finally:
        connection.close()

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "request": request,
            "user": user,
            "role": role,
            "products": active_products,
            "archived_products": archived_products,
            "forecasts": forecasts,
            "sales": sales,
            "sale_count": summary["sale_count"],
            "total_quantity": summary["total_quantity"],
            "total_revenue": summary["total_revenue"],
            "total_profit": summary["total_profit"],
            "today_revenue": summary["today_revenue"],
            "today_profit": summary["today_profit"],
            "audit_logs": audit_logs,
            "chart_daily_labels": [r[0] for r in daily_rows],
            "chart_daily_revenue": [float(r[2]) for r in daily_rows],
            "chart_daily_profit": [float(r[3]) for r in daily_rows],
            "chart_top_labels": [r["product_name"] for r in top_products],
            "chart_top_values": [float(r["total_revenue"]) for r in top_products],
            "message": message,
            "error": error,
            "ai_result": ai_result,
        },
    )


# --- YONETICI URUN ISLEMLERI (ADMIN ONLY) ---

@app.post("/products/add")
def add_product(
    request: Request,
    name: str = Form(...),
    category: str = Form("Genel"),
    price: float = Form(...),
    cost_price: float = Form(0),
    stock: int = Form(...),
    min_stock: int = Form(5),
):
    user, denied = require_admin(request)
    if denied:
        return denied
    try:
        manager.add_product(
            name,
            price,
            stock,
            category=category,
            cost_price=cost_price,
            min_stock=min_stock,
            actor=user,
        )
        return flash_redirect(request, message="Ürün başarıyla eklendi.", anchor="products-section")
    except Exception as exc:
        return flash_redirect(request, error=exc, anchor="products-section")


@app.post("/products/update")
def update_product(
    request: Request,
    product_id: int = Form(...),
    name: str = Form(""),
    category: str = Form(""),
    price: str = Form(""),
    cost_price: str = Form(""),
    stock: str = Form(""),
    min_stock: str = Form(""),
):
    user, denied = require_admin(request)
    if denied:
        return denied
    try:
        manager.update_product(
            product_id,
            name=name or None,
            price=float(price) if price.strip() else None,
            stock=int(stock) if stock.strip() else None,
            category=category or None,
            cost_price=float(cost_price) if cost_price.strip() else None,
            min_stock=int(min_stock) if min_stock.strip() else None,
            actor=user,
        )
        return flash_redirect(request, message="Ürün güncellendi.", anchor="products-section")
    except Exception as exc:
        return flash_redirect(request, error=exc, anchor="products-section")


@app.post("/products/delete")
def delete_product(request: Request, product_id: int = Form(...)):
    user, denied = require_admin(request)
    if denied:
        return denied
    try:
        result = manager.delete_product(product_id, actor=user)
        msg = "Satış geçmişi olduğu için ürün arşivlendi." if result == "archived" else "Ürün kalıcı olarak silindi."
        return flash_redirect(request, message=msg, anchor="products-section")
    except Exception as exc:
        return flash_redirect(request, error=exc, anchor="products-section")


@app.post("/products/restore")
def restore_product(request: Request, product_id: int = Form(...)):
    user, denied = require_admin(request)
    if denied:
        return denied
    try:
        manager.restore_product(product_id, actor=user)
        return flash_redirect(request, message="Ürün arşivden geri yüklendi.", anchor="products-section")
    except Exception as exc:
        return flash_redirect(request, error=exc, anchor="products-section")


# --- SATIS VE RAPOR DISA AKTARMA (ADMIN + STAFF) ---

@app.post("/sales")
def sell_product(
    request: Request,
    product_id: int = Form(...),
    quantity: int = Form(...),
):
    user, _ = get_session_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    try:
        manager.sell_product(product_id, quantity, actor=user)
        return flash_redirect(request, message="Satış işlemi tamamlandı.", anchor="sales-section")
    except Exception as exc:
        return flash_redirect(request, error=exc, anchor="sales-section")


@app.get("/export/sales.csv")
def export_sales_csv(request: Request):
    user, denied = require_admin(request)
    if denied:
        return denied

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
    output.write("\ufeff")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Satis ID", "Urun Adi", "Adet", "Birim Satis (TL)", "Birim Maliyet (TL)", "Toplam Tutar (TL)", "Net Kar (TL)", "Tarih"])
    for r in rows:
        writer.writerow([
            r[0], r[1], r[2], f"{r[3]:.2f}", f"{r[4]:.2f}", f"{r[5]:.2f}", f"{r[6]:.2f}",
            r[7].strftime("%Y-%m-%d %H:%M:%S"),
        ])

    log_audit("EXPORT", "SalesCSV", f"{len(rows)} satis kaydi CSV indirildi.", actor=user)
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=satis_raporu.csv"},
    )


# --- AI AJAN ASISTANI (SESSION UZERINDEN YANIT) ---

@app.post("/assistant")
def ask_assistant(request: Request, question: str = Form(...)):
    user, _ = get_session_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    try:
        result = ai_assistant.ask_detailed(question, actor=user)
        request.session["ai_result"] = result
        return RedirectResponse("/#assistant-section", status_code=303)
    except Exception as exc:
        return flash_redirect(request, error="AI asistan hatası: " + str(exc), anchor="assistant-section")