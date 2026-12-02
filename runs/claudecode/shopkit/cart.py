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

    @staticmethod
    def _normalize_sku(sku):
        return sku.strip().upper()

    @staticmethod
    def _validate_qty(qty):
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1:
            raise ValueError("qty must be an int of at least 1")

    def add(self, sku, qty=1):
        self._validate_qty(qty)
        sku = self._normalize_sku(sku)
        self.catalog.price_of(sku)
        self.items[sku] = self.items.get(sku, 0) + qty

    def remove(self, sku, qty=1):
        self._validate_qty(qty)
        sku = self._normalize_sku(sku)
        held = self.items.get(sku, 0)
        if held < qty:
            raise ValueError("cart holds fewer units than requested")
        remaining = held - qty
        if remaining:
            self.items[sku] = remaining
        else:
            del self.items[sku]

    def lines(self):
        return sorted(self.items.items())

    def _has_coupon(self, code):
        return code in self.coupons

    def _discount_for(self, subtotal):
        if self._has_coupon("SAVE10"):
            return (subtotal + 5) // 10
        return 0

    def _shipping_for(self, subtotal):
        if not self.items:
            return 0
        if self._has_coupon("FREESHIP") or subtotal - self._discount_for(subtotal) >= FREE_SHIPPING_FROM_CENTS:
            return 0
        return SHIPPING_CENTS

    def lines(self):
        return sorted(self.items.items())

    def subtotal(self):
        return sum(self.catalog.price_of(sku) * qty for sku, qty in self.items.items())

    def apply_coupon(self, code):
        code = code.strip().upper()
        if code not in ("SAVE10", "FREESHIP"):
            raise ValueError(f"unknown coupon: {code}")
        if code not in self.coupons:
            self.coupons.append(code)

    def discount(self):
        return self._discount_for(self.subtotal())

    def shipping(self):
        return self._shipping_for(self.subtotal())

    def total(self):
        subtotal = self.subtotal()
        return subtotal - self._discount_for(subtotal) + self._shipping_for(subtotal)
