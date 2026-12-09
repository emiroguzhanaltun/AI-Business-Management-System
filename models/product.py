from decimal import Decimal


class Product:

    def __init__(
        self,
        product_id,
        name,
        price,
        stock,
        category="Genel",
        cost_price=0,
        min_stock=5,
        is_active=True,
    ):
        self.product_id = product_id
        self.name = name
        self.category = (category or "Genel").strip()
        self.price = price
        self.cost_price = cost_price
        self.stock = stock
        self.min_stock = min_stock
        self.is_active = bool(is_active)

    @property
    def price(self):
        return self._price

    @price.setter
    def price(self, value):
        value = Decimal(str(value))
        if not value.is_finite():
            raise ValueError("Gecersiz satis fiyati!")
        if value < 0:
            raise ValueError("Satis fiyati negatif olamaz!")
        self._price = value.quantize(Decimal("0.01"))

    @property
    def cost_price(self):
        return self._cost_price

    @cost_price.setter
    def cost_price(self, value):
        value = Decimal(str(value if value is not None else 0))
        if not value.is_finite():
            raise ValueError("Gecersiz maliyet fiyati!")
        if value < 0:
            raise ValueError("Maliyet fiyati negatif olamaz!")
        self._cost_price = value.quantize(Decimal("0.01"))

    @property
    def stock(self):
        return self._stock

    @stock.setter
    def stock(self, value):
        value = int(value)
        if value < 0:
            raise ValueError("Stok negatif olamaz!")
        self._stock = value

    @property
    def min_stock(self):
        return self._min_stock

    @min_stock.setter
    def min_stock(self, value):
        value = int(value if value is not None else 5)
        if value < 0:
            raise ValueError("Kritik stok siniri negatif olamaz!")
        self._min_stock = value

    @property
    def is_low_stock(self) -> bool:
        return self._stock <= self._min_stock

    @property
    def unit_profit(self) -> Decimal:
        return (self._price - self._cost_price).quantize(Decimal("0.01"))

    @property
    def margin_percent(self) -> float:
        if self._price == 0:
            return 0.0
        return round(float((self.unit_profit / self._price) * 100), 1)

    @property
    def stock_value(self) -> Decimal:
        return (self._price * self._stock).quantize(Decimal("0.01"))

    def decrease_stock(self, amount):
        amount = int(amount)
        if amount <= 0:
            raise ValueError("Satis miktari sifirdan buyuk olmali!")
        if amount > self.stock:
            raise ValueError("Yetersiz stok!")
        self.stock -= amount

    def update(
        self,
        name=None,
        price=None,
        stock=None,
        category=None,
        cost_price=None,
        min_stock=None,
    ):
        if name is not None and name.strip():
            self.name = name.strip()
        if category is not None and category.strip():
            self.category = category.strip()
        if price is not None:
            self.price = price
        if cost_price is not None:
            self.cost_price = cost_price
        if stock is not None:
            self.stock = stock
        if min_stock is not None:
            self.min_stock = min_stock

    def show_info(self):
        print(
            f"ID: {self.product_id} | "
            f"[{self.category}] {self.name} | "
            f"Fiyat: {self.price:.2f} TL | "
            f"Maliyet: {self.cost_price:.2f} TL | "
            f"Kar: %{self.margin_percent} | "
            f"Stok: {self.stock} (Esik: {self.min_stock})"
        )