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
        self.coupons = set()

    def add(self, sku, qty=1):
        if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
            raise ValueError("qty must be an int of at least 1")
        key = sku.strip().upper()
        # Verify SKU exists in catalog (raises KeyError if unknown)
        self.catalog.price_of(key)
        self.items[key] = self.items.get(key, 0) + qty

    def remove(self, sku, qty=1):
        if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
            raise ValueError("qty must be an int of at least 1")
        key = sku.strip().upper()
        current = self.items.get(key, 0)
        if current < qty:
            raise ValueError(f"cart holds {current} of {key!r}, cannot remove {qty}")
        remaining = current - qty
        if remaining == 0:
            del self.items[key]
        else:
            self.items[key] = remaining

    def lines(self):
        return sorted(self.items.items())

    def subtotal(self):
        return sum(self.catalog.price_of(sku) * qty for sku, qty in self.items.items())

    def apply_coupon(self, code):
        if not isinstance(code, str):
            raise ValueError(f"invalid coupon code: {code!r}")
        normalized = code.upper()
        if normalized not in ("SAVE10", "FREESHIP"):
            raise ValueError(f"unknown coupon code: {code!r}")
        self.coupons.add(normalized)

    def discount(self):
        if "SAVE10" in self.coupons:
            return (self.subtotal() + 5) // 10
        return 0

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
