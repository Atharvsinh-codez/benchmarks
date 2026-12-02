SHIPPING_CENTS = 499
FREE_SHIPPING_FROM_CENTS = 5000

_COUPONS = ("SAVE10", "FREESHIP")


def _sku_key(sku):
    return sku.strip().upper()


def _positive_int(qty):
    return isinstance(qty, int) and not isinstance(qty, bool) and qty >= 1


class Cart:
    """Shopping cart on top of a Catalog.

    SKUs are handled as in Catalog: case-insensitive, whitespace ignored.

    add(sku, qty=1): qty must be an int of at least 1 (ValueError). The SKU
        must exist in the catalog (KeyError).
    remove(sku, qty=1): removes qty units. qty must be an int of at least 1
        (ValueError). Raises ValueError if the cart holds fewer than qty units
        of that SKU. A line that reaches zero disappears.
    lines(): list of (SKU, qty) tuples sorted by SKU, upper-cased.
    subtotal(): sum of price * qty in cents, using the catalog prices at the
        time of the call.
    apply_coupon(code): codes are case-insensitive. 'SAVE10' takes 10% off
        the subtotal, rounded half up to a whole cent. 'FREESHIP' makes
        shipping free. Both may be applied. Applying a code twice changes
        nothing. Any other code raises ValueError.
    discount(): the discount in cents (0 without SAVE10).
    shipping(): 0 for an empty cart, 0 with FREESHIP, 0 when
        subtotal() - discount() is at least FREE_SHIPPING_FROM_CENTS,
        otherwise SHIPPING_CENTS.
    total(): subtotal() - discount() + shipping().
    """

    def __init__(self, catalog):
        self.catalog = catalog
        self.items = {}
        self.coupons = []

    def add(self, sku, qty=1):
        if not _positive_int(qty):
            raise ValueError("qty must be an int of at least 1")
        key = _sku_key(sku)
        self.catalog.price_of(key)
        self.items[key] = self.items.get(key, 0) + qty

    def remove(self, sku, qty=1):
        if not _positive_int(qty):
            raise ValueError("qty must be an int of at least 1")
        key = _sku_key(sku)
        have = self.items.get(key, 0)
        if have < qty:
            raise ValueError("not enough units in cart")
        have -= qty
        if have == 0:
            del self.items[key]
        else:
            self.items[key] = have

    def lines(self):
        return sorted(self.items.items())

    def subtotal(self):
        prices = self.catalog.price_of
        return sum(prices(sku) * qty for sku, qty in self.items.items())

    def apply_coupon(self, code):
        if not isinstance(code, str):
            raise ValueError("unknown coupon")
        normalized = code.upper()
        if normalized not in _COUPONS:
            raise ValueError("unknown coupon")
        if normalized not in self.coupons:
            self.coupons.append(normalized)

    def discount(self):
        if "SAVE10" not in self.coupons:
            return 0
        # 10% of the subtotal, rounded half up, in integer cents.
        return (self.subtotal() + 5) // 10

    def shipping(self):
        if not self.items:
            return 0
        if "FREESHIP" in self.coupons:
            return 0
        if self.subtotal() - self.discount() >= FREE_SHIPPING_FROM_CENTS:
            return 0
        return SHIPPING_CENTS

    def total(self):
        return self.subtotal() - self.discount() + self.shipping()
