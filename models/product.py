from decimal import Decimal


class Product:

    def __init__(self, product_id, name, price, stock):
        self.product_id = product_id
        self.name = name
        self.price = price
        self.stock = stock

    @property
    def price(self):
        return self._price

    @price.setter
    def price(self, value):
        value = Decimal(str(value))

        if not value.is_finite():
            raise ValueError("Gecersiz fiyat!")

        if value < 0:
            raise ValueError("Fiyat negatif olamaz!")

        self._price = value.quantize(Decimal("0.01"))

    @property
    def stock(self):
        return self._stock

    @stock.setter
    def stock(self, value):
        value = int(value)

        if value < 0:
            raise ValueError("Stok negatif olamaz!")

        self._stock = value

    def decrease_stock(self, amount):
        amount = int(amount)

        if amount <= 0:
            raise ValueError(
                "Satis miktari sifirdan buyuk olmali!"
            )

        if amount > self.stock:
            raise ValueError("Yetersiz stok!")

        self.stock -= amount

    def update(self, name=None, price=None, stock=None):
        if name is not None and name.strip():
            self.name = name.strip()

        if price is not None:
            self.price = price

        if stock is not None:
            self.stock = stock

    def show_info(self):
        print(
            f"ID: {self.product_id} | "
            f"Urun: {self.name} | "
            f"Fiyat: {self.price:.2f} TL | "
            f"Stok: {self.stock}"
        )