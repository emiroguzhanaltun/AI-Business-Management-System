from database import initialize_database
from models.product_manager import ProductManager
from ai_assistant import AIAssistant


def get_integer(message):
    return int(input(message))


def get_float(message):
    return float(input(message))


def main():
    print("AI BUSINESS MANAGEMENT SYSTEM V2")
    print("Veritabani kontrol ediliyor...")
    initialize_database()
    print("Veritabani hazir.")

    manager = ProductManager()
    ai_assistant = AIAssistant()

    while True:
        print("\n========== AI BUSINESS MANAGEMENT SYSTEM V2 ==========")
        print("1  - Urun Ekle (Kategori & Maliyet Destekli)")
        print("2  - Aktif Urunleri Listele")
        print("3  - Urun Guncelle")
        print("4  - Urun Sil / Arsivle")
        print("5  - Arsivlenmis Urunu Geri Yukle")
        print("6  - Urun Satisi Yap")
        print("7  - Satis Gecmisini Gor")
        print("8  - Kritik Stok Raporu")
        print("9  - Akilli Stok Tukenme Tahmini (30 Gunluk Hiz)")
        print("10 - Genel Satis ve Net Kar Raporu")
        print("11 - En Cok Satilan Urunler")
        print("12 - AI Isletme Asistani (Text-to-SQL)")
        print("0  - Cikis")

        choice = input("Islem seciniz: ").strip()

        try:
            if choice == "1":
                name = input("Urun adi: ")
                category = input("Kategori (varsayilan 'Genel'): ").strip() or "Genel"
                price = get_float("Satis fiyati (TL): ")
                cost_input = input("Maliyet fiyati (TL, bos birakilabilir): ").strip()
                cost_price = float(cost_input) if cost_input else 0.0
                stock = get_integer("Urun stogu: ")

                manager.add_product(
                    name,
                    price,
                    stock,
                    category=category,
                    cost_price=cost_price,
                    actor="cli",
                )

            elif choice == "2":
                manager.list_products()

            elif choice == "3":
                product_id = get_integer("Urun ID: ")
                name = input("Yeni urun adi (bos birakilabilir): ")
                category = input("Yeni kategori (bos birakilabilir): ")
                price_input = input("Yeni satis fiyati (bos birakilabilir): ")
                cost_input = input("Yeni maliyet fiyati (bos birakilabilir): ")
                stock_input = input("Yeni stok (bos birakilabilir): ")

                manager.update_product(
                    product_id,
                    name=name if name.strip() else None,
                    price=float(price_input) if price_input.strip() else None,
                    stock=int(stock_input) if stock_input.strip() else None,
                    category=category if category.strip() else None,
                    cost_price=float(cost_input) if cost_input.strip() else None,
                    actor="cli",
                )

            elif choice == "4":
                product_id = get_integer("Silinecek/Arsivlenecek urun ID: ")
                manager.delete_product(product_id, actor="cli")

            elif choice == "5":
                all_products = manager.get_products(include_inactive=True)
                archived = [p for p in all_products if not p.is_active]
                if not archived:
                    print("Arsivlenmis urun bulunmuyor.")
                    continue
                print("\n--- ARSIVLENMIS URUNLER ---")
                for p in archived:
                    p.show_info()
                product_id = get_integer("Geri yuklenecek urun ID: ")
                manager.restore_product(product_id, actor="cli")
                print("Urun arsivden geri yuklendi!")

            elif choice == "6":
                product_id = get_integer("Urun ID: ")
                amount = get_integer("Satis miktari: ")
                manager.sell_product(product_id, amount, actor="cli")

            elif choice == "7":
                manager.list_sales()

            elif choice == "8":
                manager.show_low_stock()

            elif choice == "9":
                forecasts = manager.get_stock_forecasts()
                print("\n--- STOK TUKENME TAHMINI (30 GUNLUK SATIS HIZI) ---")
                for f in forecasts:
                    days_txt = (
                        f"~{f['days_left']} gun"
                        if f["days_left"] is not None
                        else "Son 30 gunde satis yok"
                    )
                    print(
                        f"ID: {f['product_id']} | [{f['category']}] {f['name']} | "
                        f"Stok: {f['stock']} | Hiz: {f['daily_velocity']} adet/gun | Tahmin: {days_txt}"
                    )

            elif choice == "10":
                manager.show_sales_report()

            elif choice == "11":
                manager.show_top_products()

            elif choice == "12":
                print("\n========== AI ISLETME ASISTANI (TEXT-TO-SQL) ==========")
                print("Sorunuzu yazin. Cikmak icin '0' yazin.")
                while True:
                    question = input("\nSorunuz: ").strip()
                    if question == "0":
                        break
                    ai_assistant.ask(question)

            elif choice == "0":
                print("Program kapatiliyor...")
                break

            else:
                print("Gecersiz islem!")

        except ValueError as error:
            print(f"Hata: {error}")
        except Exception as error:
            print(f"Beklenmeyen hata: {error}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("\nProgram baslatilamadi!")
        print(f"Hata: {error}")