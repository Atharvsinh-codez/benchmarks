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
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1:
            raise ValueError("qty must be an int of at least 1")
        sku = sku.strip().upper()
        if sku not in self.catalog.prices:
            raise KeyError(sku)
        self.items[sku] = self.items.get(sku, 0) + qty

    def remove(self, sku, qty=1):
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1:
            raise ValueError("qty must be an int of at least 1")
        sku = sku.strip().upper()
        held = self.items.get(sku, 0)
        if held < qty:
            raise ValueError("not enough units")
        if held == qty:
            del self.items[sku]
        else:
            self.items[sku] = held - qty

    def lines(self):
        return sorted(self.items.items())

    def subtotal(self):
        return sum(self.catalog.price_of(sku) * qty for sku, qty in self.items.items())

    def apply_coupon(self, code):
        normalized = str(code).strip().upper()
        if normalized not in {"SAVE10", "FREESHIP"}:
            raise ValueError("unknown coupon")
        if normalized not in self.coupons:
            self.coupons.append(normalized)

    def discount(self):
        if "SAVE10" in self.coupons:
            cents = self.subtotal()
            return (cents + 5) // 10
        return 0

    def shipping(self):
        if not self.items or "FREESHIP" in self.coupons or self.subtotal() - self.discount() >= FREE_SHIPPING_FROM_CENTS:
            return 0
        return SHIPPING_CENTS

    def total(self):
        return self.subtotal() - self.discount() + self.shipping()
