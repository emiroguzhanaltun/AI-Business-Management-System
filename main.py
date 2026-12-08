
from database import initialize_database
from models.product_manager import ProductManager
from ai_assistant import AIAssistant


def get_integer(message):
    return int(input(message))


def get_float(message):
    return float(input(message))


def main():

    print("AI BUSINESS MANAGEMENT SYSTEM")
    print("Veritabani kontrol ediliyor...")

    initialize_database()

    print("Veritabani hazir.")

    manager = ProductManager()
    ai_assistant = AIAssistant()

    while True:

        print("\n========== AI BUSINESS MANAGEMENT SYSTEM ==========")
        print("1 - Urun Ekle")
        print("2 - Urunleri Listele")
        print("3 - Urun Guncelle")
        print("4 - Urun Sil")
        print("5 - Urun Satisi Yap")
        print("6 - Satis Gecmisini Gor")
        print("7 - Kritik Stok Raporu")
        print("8 - Genel Satis Raporu")
        print("9 - En Cok Satilan Urunler")
        print("10 - AI Isletme Asistani")
        print("0 - Cikis")

        choice = input("Islem seciniz: ").strip()

        try:

            if choice == "1":

                name = input("Urun adi: ")
                price = get_float("Urun fiyati: ")
                stock = get_integer("Urun stogu: ")

                manager.add_product(name, price, stock)

            elif choice == "2":

                manager.list_products()

            elif choice == "3":

                product_id = get_integer("Urun ID: ")

                name = input(
                    "Yeni urun adi (bos birakilabilir): "
                )

                price_input = input(
                    "Yeni fiyat (bos birakilabilir): "
                )

                stock_input = input(
                    "Yeni stok (bos birakilabilir): "
                )

                price = (
                    float(price_input)
                    if price_input.strip()
                    else None
                )

                stock = (
                    int(stock_input)
                    if stock_input.strip()
                    else None
                )

                manager.update_product(
                    product_id,
                    name if name.strip() else None,
                    price,
                    stock
                )

            elif choice == "4":

                product_id = get_integer(
                    "Silinecek urun ID: "
                )

                manager.delete_product(product_id)

            elif choice == "5":

                product_id = get_integer("Urun ID: ")
                amount = get_integer("Satis miktari: ")

                manager.sell_product(product_id, amount)

            elif choice == "6":

                manager.list_sales()

            elif choice == "7":

                manager.show_low_stock()

            elif choice == "8":

                manager.show_sales_report()

            elif choice == "9":

                manager.show_top_products()

            elif choice == "10":

                print("\n========== AI ISLETME ASISTANI ==========")
                print("Sorunuzu yazin.")
                print("Cikmak icin '0' yazin.")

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
