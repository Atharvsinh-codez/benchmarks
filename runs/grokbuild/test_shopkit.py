"""Tests for shopkit, including one named test for each support ticket."""

import unittest

from shopkit import Cart, Catalog, daily_report, format_cents, parse_price
from shopkit.cart import FREE_SHIPPING_FROM_CENTS, SHIPPING_CENTS


class TestMoney(unittest.TestCase):
    def test_t1_price_19_99_is_1999_cents(self):
        self.assertEqual(parse_price("19.99"), 1999)
        catalog = Catalog([("widget", "19.99")])
        cart = Cart(catalog)
        cart.add("widget")
        self.assertEqual(catalog.price_of("widget"), 1999)
        self.assertEqual(cart.subtotal(), 1999)

    def test_t2_refund_of_five_cents(self):
        self.assertEqual(format_cents(-5), "-0.05")
        lines = daily_report([{"date": "2026-04-01", "total_cents": -5}])
        self.assertEqual(lines, ["2026-04-01: 1 order, -0.05"])

    def test_parse_variants(self):
        self.assertEqual(parse_price("5"), 500)
        self.assertEqual(parse_price("0.5"), 50)
        self.assertEqual(parse_price("0.50"), 50)
        self.assertEqual(parse_price("  12.3 "), 1230)
        self.assertEqual(parse_price("0"), 0)

    def test_parse_large_exact(self):
        text = "9" * 40 + ".99"
        self.assertEqual(parse_price(text), int("9" * 40) * 100 + 99)

    def test_parse_rejects_bad_text(self):
        for bad in ("", "   ", ".5", "5.", "1e2", "-1.00", "+2", "12.345", "1.2.3", "abc"):
            with self.assertRaises(ValueError):
                parse_price(bad)

    def test_format_signs(self):
        self.assertEqual(format_cents(1234), "12.34")
        self.assertEqual(format_cents(5), "0.05")
        self.assertEqual(format_cents(0), "0.00")
        self.assertEqual(format_cents(-1234), "-12.34")
        self.assertEqual(format_cents(-100), "-1.00")


class TestCatalog(unittest.TestCase):
    def test_t3_override_does_not_leak_across_catalogs(self):
        rows = [("mug", "10.00")]
        first = Catalog(rows)
        second = Catalog(rows)
        first.set_override("mug", 250)
        self.assertEqual(first.price_of("mug"), 250)
        self.assertEqual(second.price_of("mug"), 1000)
        first.clear_overrides()
        self.assertEqual(first.price_of("mug"), 1000)
        self.assertEqual(second.price_of("MUG"), 1000)

    def test_overrides_dict_is_copied(self):
        passed = {"A": 100}
        catalog = Catalog([("A", "9.00")], passed)
        passed["A"] = 1
        passed["B"] = 2
        self.assertEqual(catalog.price_of("A"), 100)
        catalog.set_override("a", 50)
        self.assertEqual(passed["A"], 1)
        self.assertEqual(catalog.price_of("A"), 50)

    def test_duplicate_sku(self):
        with self.assertRaises(ValueError):
            Catalog([("ab", "1.00"), (" AB ", "2.00")])

    def test_unknown_sku_and_override(self):
        catalog = Catalog([("A", "1.00")])
        with self.assertRaises(KeyError):
            catalog.price_of("missing")
        with self.assertRaises(KeyError):
            catalog.set_override("missing", 10)

    def test_sku_normalization(self):
        catalog = Catalog([("  ab ", "1.50")])
        self.assertEqual(catalog.price_of("AB"), 150)
        self.assertEqual(catalog.price_of(" ab "), 150)

    def test_clear_overrides_only_prices(self):
        catalog = Catalog([("A", "3.00"), ("B", "4.00")])
        catalog.set_override("A", 1)
        catalog.set_override("b", 2)
        catalog.clear_overrides()
        self.assertEqual(catalog.price_of("A"), 300)
        self.assertEqual(catalog.price_of("B"), 400)


class TestCart(unittest.TestCase):
    def test_t4_shipping_after_discount(self):
        catalog = Catalog([("item", "52.00")])
        cart = Cart(catalog)
        cart.add("item")
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.subtotal(), 5200)
        self.assertEqual(cart.discount(), 520)
        self.assertEqual(cart.subtotal() - cart.discount(), 4680)
        self.assertEqual(cart.shipping(), SHIPPING_CENTS)
        self.assertEqual(cart.total(), 4680 + SHIPPING_CENTS)

    def test_t5_save10_half_up(self):
        catalog = Catalog([("item", "0.25")])
        cart = Cart(catalog)
        cart.add("item")
        cart.apply_coupon("save10")
        self.assertEqual(cart.subtotal(), 25)
        self.assertEqual(cart.discount(), 3)
        # 4.5 cents is another half that banker's rounding would send the wrong way.
        other = Cart(Catalog([("item", "0.45")]))
        other.add("item")
        other.apply_coupon("SAVE10")
        self.assertEqual(other.discount(), 5)

    def test_half_up_boundaries(self):
        def discount_for(cents_text):
            cart = Cart(Catalog([("A", cents_text)]))
            cart.add("A")
            cart.apply_coupon("SAVE10")
            return cart.discount()

        self.assertEqual(discount_for("0.05"), 1)
        self.assertEqual(discount_for("0.15"), 2)
        self.assertEqual(discount_for("0.20"), 2)
        self.assertEqual(discount_for("0.04"), 0)

    def test_empty_cart_shipping(self):
        cart = Cart(Catalog([("A", "1.00")]))
        self.assertEqual(cart.shipping(), 0)
        self.assertEqual(cart.total(), 0)

    def test_freeship_and_threshold(self):
        catalog = Catalog([("A", "10.00")])
        cart = Cart(catalog)
        cart.add("A")
        self.assertEqual(cart.shipping(), SHIPPING_CENTS)
        cart.apply_coupon("freeship")
        self.assertEqual(cart.shipping(), 0)
        self.assertEqual(cart.discount(), 0)

        exact = Cart(Catalog([("A", "50.00")]))
        exact.add("A")
        self.assertEqual(exact.subtotal(), FREE_SHIPPING_FROM_CENTS)
        self.assertEqual(exact.shipping(), 0)
        under = Cart(Catalog([("A", "49.99")]))
        under.add("A")
        self.assertEqual(under.shipping(), SHIPPING_CENTS)

    def test_threshold_uses_discounted_total(self):
        # 55.56 - 10% = 50.00 exactly, so shipping is free.
        free = Cart(Catalog([("A", "55.56")]))
        free.add("A")
        free.apply_coupon("SAVE10")
        self.assertEqual(free.subtotal() - free.discount(), 5000)
        self.assertEqual(free.shipping(), 0)
        charged = Cart(Catalog([("A", "55.55")]))
        charged.add("A")
        charged.apply_coupon("SAVE10")
        self.assertLess(charged.subtotal() - charged.discount(), 5000)
        self.assertEqual(charged.shipping(), SHIPPING_CENTS)

    def test_coupon_rules(self):
        cart = Cart(Catalog([("A", "10.00")]))
        cart.add("A")
        cart.apply_coupon("Save10")
        cart.apply_coupon("SAVE10")
        cart.apply_coupon("FREESHIP")
        self.assertEqual(cart.discount(), 100)
        self.assertEqual(cart.shipping(), 0)
        with self.assertRaises(ValueError):
            cart.apply_coupon("HALF")
        with self.assertRaises(ValueError):
            cart.apply_coupon(10)

    def test_add_remove_and_lines(self):
        catalog = Catalog([("ab", "1.00"), ("cd", "2.00")])
        cart = Cart(catalog)
        cart.add(" AB ", 2)
        cart.add("ab", 1)
        cart.add("cd")
        self.assertEqual(cart.lines(), [("AB", 3), ("CD", 1)])
        self.assertEqual(cart.subtotal(), 500)
        cart.remove("ab", 3)
        self.assertEqual(cart.lines(), [("CD", 1)])
        with self.assertRaises(ValueError):
            cart.remove("cd", 2)
        with self.assertRaises(ValueError):
            cart.add("ab", 0)
        with self.assertRaises(ValueError):
            cart.add("ab", True)
        with self.assertRaises(KeyError):
            cart.add("nope")

    def test_price_at_call_time(self):
        catalog = Catalog([("A", "5.00")])
        cart = Cart(catalog)
        cart.add("A", 2)
        self.assertEqual(cart.subtotal(), 1000)
        catalog.set_override("A", 100)
        self.assertEqual(cart.subtotal(), 200)


class TestReport(unittest.TestCase):
    def test_t6_one_order_and_unique_days(self):
        orders = [
            {"date": "2026-02-02", "total_cents": 100},
            {"date": "2026-02-01", "total_cents": 200},
            {"date": "2026-02-02", "total_cents": 300},
        ]
        snapshot = [dict(order) for order in orders]
        lines = daily_report(orders)
        self.assertEqual(
            lines,
            [
                "2026-02-01: 1 order, 2.00",
                "2026-02-02: 2 orders, 4.00",
            ],
        )
        self.assertEqual(orders, snapshot)

    def test_empty_orders(self):
        self.assertEqual(daily_report([]), [])

    def test_several_orders_wording(self):
        lines = daily_report(
            [
                {"date": "2026-01-05", "total_cents": 10000},
                {"date": "2026-01-05", "total_cents": 2000},
                {"date": "2026-01-05", "total_cents": 345},
            ]
        )
        self.assertEqual(lines, ["2026-01-05: 3 orders, 123.45"])

    def test_refund_mixed_into_day(self):
        lines = daily_report(
            [
                {"date": "2026-03-01", "total_cents": 100},
                {"date": "2026-03-01", "total_cents": -40},
            ]
        )
        self.assertEqual(lines, ["2026-03-01: 2 orders, 0.60"])


if __name__ == "__main__":
    unittest.main()
