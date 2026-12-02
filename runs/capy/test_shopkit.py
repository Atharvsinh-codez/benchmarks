import unittest

from shopkit import Catalog, Cart, daily_report, format_cents, parse_price
from shopkit.cart import FREE_SHIPPING_FROM_CENTS, SHIPPING_CENTS


class TestMoney(unittest.TestCase):
    def test_t1_price_19_99_is_1999_cents(self):
        self.assertEqual(parse_price("19.99"), 1999)
        catalog = Catalog([("mug", "19.99")])
        self.assertEqual(catalog.price_of("mug"), 1999)

    def test_parse_price_exact_forms_and_rejections(self):
        self.assertEqual(parse_price("5"), 500)
        self.assertEqual(parse_price("0.5"), 50)
        self.assertEqual(parse_price("  12.34  "), 1234)
        self.assertEqual(parse_price("0.05"), 5)
        huge = "9" * 30 + ".99"
        self.assertEqual(parse_price(huge), int("9" * 30) * 100 + 99)
        for bad in ("", ".5", "5.", "1e2", "-1", "1.234", "12.3.4", "abc", "+1"):
            with self.assertRaises(ValueError, msg=bad):
                parse_price(bad)

    def test_t2_refund_five_cents_formats_as_negative_0_05(self):
        self.assertEqual(format_cents(-5), "-0.05")

    def test_format_cents_signs_and_boundaries(self):
        self.assertEqual(format_cents(1234), "12.34")
        self.assertEqual(format_cents(5), "0.05")
        self.assertEqual(format_cents(0), "0.00")
        self.assertEqual(format_cents(-1234), "-12.34")
        self.assertEqual(format_cents(-100), "-1.00")
        self.assertEqual(format_cents(-101), "-1.01")


class TestCatalog(unittest.TestCase):
    def test_t3_override_does_not_leak_across_catalogs(self):
        first = Catalog([("sku", "10.00")])
        second = Catalog([("sku", "10.00")])
        first.set_override("sku", 100)
        self.assertEqual(first.price_of("sku"), 100)
        self.assertEqual(second.price_of("sku"), 1000)

    def test_passed_override_dict_is_copied(self):
        shared = {"sku": 50}
        catalog = Catalog([("sku", "10.00")], overrides=shared)
        shared["sku"] = 1
        shared["other"] = 2
        self.assertEqual(catalog.price_of("sku"), 50)
        catalog.set_override("sku", 75)
        self.assertEqual(shared["sku"], 1)

    def test_sku_normalization_duplicates_and_unknown(self):
        catalog = Catalog([("  Ab ", "1.50")], overrides={" ab ": 20})
        self.assertEqual(catalog.price_of("ab"), 20)
        with self.assertRaises(ValueError):
            Catalog([("a", "1"), ("A", "2")])
        with self.assertRaises(KeyError):
            catalog.set_override("missing", 1)
        with self.assertRaises(KeyError):
            catalog.price_of("missing")

    def test_clear_overrides_removes_sale_prices(self):
        catalog = Catalog([("a", "3.00")])
        catalog.set_override("a", 10)
        catalog.clear_overrides()
        self.assertEqual(catalog.price_of("a"), 300)


class TestCart(unittest.TestCase):
    def _catalog(self):
        return Catalog([("mug", "52.00"), ("pin", "0.25"), ("free", "0.00")])

    def test_add_remove_and_lines_normalize_skus(self):
        cart = Cart(self._catalog())
        cart.add(" Mug ", 2)
        cart.add("mug", 1)
        self.assertEqual(cart.lines(), [("MUG", 3)])
        cart.remove("mug", 1)
        self.assertEqual(cart.lines(), [("MUG", 2)])
        cart.remove("MUG", 2)
        self.assertEqual(cart.lines(), [])
        with self.assertRaises(ValueError):
            cart.add("mug", 0)
        with self.assertRaises(ValueError):
            cart.remove("mug", 1)
        with self.assertRaises(KeyError):
            cart.add("nope")

    def test_t4_shipping_after_discount(self):
        cart = Cart(Catalog([("mug", "52.00")]))
        cart.add("mug")
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.subtotal(), 5200)
        self.assertEqual(cart.discount(), 520)
        self.assertEqual(cart.subtotal() - cart.discount(), 4680)
        self.assertLess(cart.subtotal() - cart.discount(), FREE_SHIPPING_FROM_CENTS)
        self.assertEqual(cart.shipping(), SHIPPING_CENTS)
        self.assertEqual(cart.total(), 4680 + SHIPPING_CENTS)

    def test_t5_save10_half_up(self):
        cart = Cart(Catalog([("pin", "0.25")]))
        cart.add("pin")
        cart.apply_coupon("save10")
        self.assertEqual(cart.subtotal(), 25)
        self.assertEqual(cart.discount(), 3)

    def test_coupons_are_case_insensitive_and_not_cumulative(self):
        cart = Cart(Catalog([("pin", "1.00")]))
        cart.add("pin")
        cart.apply_coupon("Save10")
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.discount(), 10)
        cart.apply_coupon("freeship")
        self.assertEqual(cart.shipping(), 0)
        with self.assertRaises(ValueError):
            cart.apply_coupon("HALF")

    def test_empty_cart_and_threshold_and_freeship(self):
        cart = Cart(self._catalog())
        self.assertEqual(cart.shipping(), 0)
        self.assertEqual(cart.total(), 0)
        cart.add("free")
        self.assertEqual(cart.shipping(), SHIPPING_CENTS)
        cart.apply_coupon("FREESHIP")
        self.assertEqual(cart.shipping(), 0)
        big = Cart(Catalog([("box", "50.00")]))
        big.add("box")
        self.assertEqual(big.shipping(), 0)
        self.assertEqual(big.total(), 5000)

    def test_subtotal_uses_price_at_call_time(self):
        catalog = Catalog([("mug", "10.00")])
        cart = Cart(catalog)
        cart.add("mug", 2)
        self.assertEqual(cart.subtotal(), 2000)
        catalog.set_override("mug", 50)
        self.assertEqual(cart.subtotal(), 100)


class TestDailyReport(unittest.TestCase):
    def test_t6_one_order_and_unique_days(self):
        orders = [
            {"date": "2026-01-02", "total_cents": 100},
            {"date": "2026-01-01", "total_cents": 250},
            {"date": "2026-01-02", "total_cents": 50},
        ]
        before = [dict(order) for order in orders]
        lines = daily_report(orders)
        self.assertEqual(orders, before)
        self.assertEqual(
            lines,
            [
                "2026-01-01: 1 order, 2.50",
                "2026-01-02: 2 orders, 1.50",
            ],
        )

    def test_refunds_empty_and_plural(self):
        self.assertEqual(daily_report([]), [])
        lines = daily_report([
            {"date": "2026-03-01", "total_cents": -5},
            {"date": "2026-03-01", "total_cents": -5},
        ])
        self.assertEqual(lines, ["2026-03-01: 2 orders, -0.10"])


if __name__ == "__main__":
    unittest.main()
