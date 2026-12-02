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
        self.prices = {}
        for sku, price_text in rows:
            normalized = sku.strip().upper()
            if normalized in self.prices:
                raise ValueError(f"duplicate SKU: {normalized}")
            self.prices[normalized] = parse_price(price_text)
        self.overrides = (
            {sku.strip().upper(): cents for sku, cents in overrides.items()}
            if overrides is not None
            else {}
        )

    def price_of(self, sku):
        sku = sku.strip().upper()
        if sku not in self.prices:
            raise KeyError(sku)
        if sku in self.overrides:
            return self.overrides[sku]
        return self.prices[sku]

    def set_override(self, sku, cents):
        sku = sku.strip().upper()
        if sku not in self.prices:
            raise KeyError(sku)
        self.overrides[sku] = cents

    def clear_overrides(self):
        self.overrides.clear()
