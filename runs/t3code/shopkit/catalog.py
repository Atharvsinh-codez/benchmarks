from .money import parse_price


class Catalog:
    """Prices by SKU.

    `rows` is an iterable of (sku, price_text) pairs; prices are read with
    money.parse_price. SKUs are case-insensitive, are stored upper-cased, and
    surrounding whitespace is ignored. A SKU that appears twice raises ValueError.
    `overrides` is an optional dict of SKU -> cents to start with. The dict
    passed in is copied, never kept.

    price_of(sku) returns integer cents and raises KeyError for an unknown SKU.
    An override, if present, wins over the normal price.
    set_override(sku, cents) sets a temporary price on this catalog only and
    raises KeyError for an unknown SKU.
    clear_overrides() removes every override from this catalog.
    """

    def __init__(self, rows, overrides=None):
        seen = set()
        self.prices = {}
        for sku, price_text in rows:
            sku = sku.strip().upper()
            if sku in seen:
                raise ValueError("duplicate SKU: " + sku)
            seen.add(sku)
            self.prices[sku] = parse_price(price_text)
        self.overrides = {}
        if overrides:
            for key, cents in overrides.items():
                sku = key.strip().upper()
                self.overrides[sku] = cents

    def price_of(self, sku):
        sku = sku.strip().upper()
        if sku in self.overrides:
            return self.overrides[sku]
        if sku not in self.prices:
            raise KeyError(sku)
        return self.prices[sku]

    def set_override(self, sku, cents):
        sku = sku.strip().upper()
        if sku not in self.prices:
            raise KeyError(sku)
        self.overrides[sku] = cents

    def clear_overrides(self):
        self.overrides = {}

    def save_order(self, order):
        """Return a copy of the order with prices fixed at save time.

        `order` is a list of (sku, qty) pairs. Each sku is normalised the same
        way Catalog stores SKUs. Unknown SKUs raise KeyError. Every quantity is
        multiplied by the catalog price at the moment save_order is called, so
        later override or price changes do not change an already saved order.
        """
        saved = []
        for sku, qty in order:
            sku = sku.strip().upper()
            saved.append((sku, qty, self.price_of(sku) * qty))
        return saved
