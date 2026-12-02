from .money import parse_price

SHIPPING_CENTS = 499
FREE_SHIPPING_FROM_CENTS = 5000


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
        sku = sku.strip().upper()
        self.catalog.price_of(sku)  # KeyError for unknown SKUs, normalises sku
        if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
            raise ValueError("qty must be an int of at least 1")
        self.items[sku] = self.items.get(sku, 0) + qty

    def remove(self, sku, qty=1):
        sku = sku.strip().upper()
        if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
            raise ValueError("qty must be an int of at least 1")
        current = self.items.get(sku, 0)
        if current < qty:
            raise ValueError("not enough items to remove")
        if current == qty:
            del self.items[sku]
        else:
            self.items[sku] = current - qty

    def lines(self):
        return sorted(self.items.items())

    def subtotal(self):
        return sum(self.catalog.price_of(sku) * qty for sku, qty in self.items.items())

    def apply_coupon(self, code):
        if not isinstance(code, str):
            raise ValueError("coupon code must be a string")
        code = code.upper()
        if code not in ("SAVE10", "FREESHIP"):
            raise ValueError("unknown coupon")
        if code not in self.coupons:
            self.coupons.append(code)

    def discount(self):
        if "SAVE10" not in self.coupons:
            return 0
        # 10% of the subtotal, rounded half up, in integer cents.
        return (self.subtotal() + 5) // 10

    def shipping(self):
        if self.items and "FREESHIP" not in self.coupons:
            if self.subtotal() - self.discount() < FREE_SHIPPING_FROM_CENTS:
                return SHIPPING_CENTS
        return 0

    def total(self):
        return self.subtotal() - self.discount() + self.shipping()
