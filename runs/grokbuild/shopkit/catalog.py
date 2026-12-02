from .money import parse_price


def _sku_key(sku):
    return sku.strip().upper()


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
        if overrides is None:
            overrides = {}
        self.prices = {}
        for sku, price_text in rows:
            key = _sku_key(sku)
            if key in self.prices:
                raise ValueError(f"duplicate SKU {key}")
            self.prices[key] = parse_price(price_text)
        self.overrides = {_sku_key(sku): cents for sku, cents in overrides.items()}

    def price_of(self, sku):
        key = _sku_key(sku)
        if key not in self.prices:
            raise KeyError(key)
        if key in self.overrides:
            return self.overrides[key]
        return self.prices[key]

    def set_override(self, sku, cents):
        key = _sku_key(sku)
        if key not in self.prices:
            raise KeyError(key)
        self.overrides[key] = cents

    def clear_overrides(self):
        self.overrides.clear()
