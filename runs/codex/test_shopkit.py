import unittest

from shopkit import Cart, Catalog, daily_report, format_cents, parse_price


class ShopkitTests(unittest.TestCase):
    def test_t1_exact_catalog_price(self):
        self.assertEqual(Catalog([("A", "19.99")]).price_of("a"), 1999)

    def test_t2_negative_five_cents(self):
        self.assertEqual(daily_report([{"date": "2026-01-01", "total_cents": -5}]), ["2026-01-01: 1 order, -0.05"])

    def test_t3_independent_overrides(self):
        a = Catalog([("A", "1.00")])
        b = Catalog([("A", "1.00")])
        a.set_override("a", 50)
        self.assertEqual(b.price_of("a"), 100)

    def test_t4_shipping_after_discount(self):
        cart = Cart(Catalog([("A", "52.00")]))
        cart.add("A")
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.shipping(), 499)
        self.assertEqual(cart.total(), 5179)

    def test_t5_discount_half_up(self):
        cart = Cart(Catalog([("A", "0.25")]))
        cart.add("A")
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.discount(), 3)
        small = Cart(Catalog([("A", "0.11")]))
        small.add("A")
        small.apply_coupon("SAVE10")
        self.assertEqual(small.discount(), 1)

    def test_t6_daily_group_and_singular(self):
        orders = [{"date": "2026-01-02", "total_cents": 100}, {"date": "2026-01-01", "total_cents": 50}, {"date": "2026-01-02", "total_cents": 25}]
        self.assertEqual(daily_report(orders), ["2026-01-01: 1 order, 0.50", "2026-01-02: 2 orders, 1.25"])

    def test_price_one_decimal(self):
        self.assertEqual(parse_price(" 0.5 "), 50)

    def test_price_leading_zeros(self):
        self.assertEqual(parse_price("0005"), 500)

    def test_price_large_exact(self):
        self.assertEqual(parse_price("12345678901234567890.99"), 1234567890123456789099)

    def test_price_arbitrarily_large(self):
        digits = "9" * 5000
        self.assertEqual(format_cents(parse_price(digits)), digits + ".00")

    def test_price_bad_three_decimals(self):
        with self.assertRaises(ValueError):
            parse_price("1.999")

    def test_price_bad_sign(self):
        with self.assertRaises(ValueError):
            parse_price("-1")

    def test_price_bad_dot(self):
        with self.assertRaises(ValueError):
            parse_price(".5")

    def test_format_negative(self):
        self.assertEqual(format_cents(-1234), "-12.34")

    def test_catalog_duplicate_normalized_sku(self):
        with self.assertRaises(ValueError):
            Catalog([("a", "1"), (" A ", "2")])

    def test_catalog_copies_overrides(self):
        overrides = {"A": 50}
        catalog = Catalog([("A", "1")], overrides)
        overrides["A"] = 60
        self.assertEqual(catalog.price_of("A"), 50)

    def test_catalog_clear_overrides(self):
        catalog = Catalog([("A", "1")], {"A": 50})
        catalog.clear_overrides()
        self.assertEqual(catalog.price_of("A"), 100)

    def test_catalog_unknown(self):
        with self.assertRaises(KeyError):
            Catalog([("A", "1")]).price_of("B")

    def test_catalog_unknown_override_still_unknown(self):
        with self.assertRaises(KeyError):
            Catalog([("A", "1")], {"B": 50}).price_of("B")

    def test_cart_add_remove(self):
        cart = Cart(Catalog([("A", "1")]))
        cart.add(" a ", 2)
        cart.remove("A")
        self.assertEqual(cart.lines(), [("A", 1)])

    def test_cart_remove_zero_line(self):
        cart = Cart(Catalog([("A", "1")]))
        cart.add("A")
        cart.remove("A")
        self.assertEqual(cart.lines(), [])

    def test_cart_invalid_qty(self):
        cart = Cart(Catalog([("A", "1")]))
        with self.assertRaises(ValueError):
            cart.add("A", True)

    def test_cart_subtotal_uses_current_price(self):
        catalog = Catalog([("A", "1")])
        cart = Cart(catalog)
        cart.add("A")
        catalog.set_override("A", 50)
        self.assertEqual(cart.subtotal(), 50)

    def test_cart_freeship(self):
        cart = Cart(Catalog([("A", "1")]))
        cart.add("A")
        cart.apply_coupon("freeship")
        self.assertEqual(cart.shipping(), 0)

    def test_cart_empty_shipping(self):
        self.assertEqual(Cart(Catalog([])).shipping(), 0)

    def test_cart_zero_price_item_still_ships(self):
        cart = Cart(Catalog([("A", "0")]))
        cart.add("A")
        self.assertEqual(cart.shipping(), 499)

    def test_cart_coupon_idempotent(self):
        cart = Cart(Catalog([("A", "1")]))
        cart.add("A")
        cart.apply_coupon("SAVE10")
        cart.apply_coupon("save10")
        self.assertEqual(cart.discount(), 10)

    def test_report_input_unchanged(self):
        orders = [{"date": "2026-01-01", "total_cents": 1}]
        daily_report(orders)
        self.assertEqual(orders, [{"date": "2026-01-01", "total_cents": 1}])

    def test_report_empty(self):
        self.assertEqual(daily_report([]), [])
