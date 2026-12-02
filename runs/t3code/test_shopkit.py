"""Shopkit tests, including one test per support ticket."""

import unittest

from shopkit.cart import FREE_SHIPPING_FROM_CENTS, SHIPPING_CENTS, Cart
from shopkit.catalog import Catalog
from shopkit.money import format_cents, parse_price
from shopkit.report import daily_report


def catalog_with(*rows, overrides=None):
    return Catalog(rows, overrides)


class TestMoney(unittest.TestCase):
    def test_t1_price_19_99_is_1999_cents(self):
        self.assertEqual(parse_price("19.99"), 1999)

    def test_t2_refund_of_five_cents_formats_as_minus_0_05(self):
        self.assertEqual(format_cents(-5), "-0.05")

    def test_parse_half_dollar_and_whitespace(self):
        self.assertEqual(parse_price("0.5"), 50)
        self.assertEqual(parse_price("  5 "), 500)
        self.assertEqual(parse_price("12.34"), 1234)

    def test_parse_rejects_bad_text(self):
        for bad in ("", ".5", "5.", "1e2", "-1", "1.234", "12.3.4", "+2"):
            with self.assertRaises(ValueError):
                parse_price(bad)

    def test_parse_is_exact_for_a_large_price(self):
        self.assertEqual(parse_price("9007199254740993.25"), 900719925474099325)

    def test_format_signs_and_padding(self):
        self.assertEqual(format_cents(1234), "12.34")
        self.assertEqual(format_cents(5), "0.05")
        self.assertEqual(format_cents(0), "0.00")
        self.assertEqual(format_cents(-1234), "-12.34")


class TestCatalog(unittest.TestCase):
    def test_t3_override_does_not_leak_across_catalogs(self):
        rows = [("widget", "19.99")]
        first = Catalog(rows)
        second = Catalog(rows)
        first.set_override("widget", 50)
        self.assertEqual(first.price_of("widget"), 50)
        self.assertEqual(second.price_of(" widget "), 1999)
        shared = {"widget": 10}
        third = Catalog(rows, shared)
        shared["widget"] = 99
        self.assertEqual(third.price_of("WIDGET"), 10)

    def test_duplicate_sku_rejected(self):
        with self.assertRaises(ValueError):
            Catalog([("a", "1.00"), ("A", "2.00")])

    def test_unknown_sku_and_override_lifecycle(self):
        cat = catalog_with(("ab", "1.50"))
        with self.assertRaises(KeyError):
            cat.price_of("nope")
        with self.assertRaises(KeyError):
            cat.set_override("nope", 10)
        cat.set_override("ab", 25)
        self.assertEqual(cat.price_of("AB"), 25)
        cat.clear_overrides()
        self.assertEqual(cat.price_of("ab"), 150)

    def test_save_order_freezes_prices(self):
        cat = catalog_with(("pen", "2.00"))
        saved = cat.save_order([(" pen ", 3)])
        cat.set_override("pen", 1)
        self.assertEqual(saved, [("PEN", 3, 600)])
        self.assertEqual(cat.price_of("pen"), 1)


class TestCart(unittest.TestCase):
    def setUp(self):
        self.catalog = catalog_with(("A", "52.00"), ("b", "0.25"), ("c", "19.99"))

    def test_t4_shipping_after_discount(self):
        cart = Cart(self.catalog)
        cart.add("A")
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.subtotal(), 5200)
        self.assertEqual(cart.discount(), 520)
        self.assertEqual(cart.subtotal() - cart.discount(), 4680)
        self.assertLess(cart.subtotal() - cart.discount(), FREE_SHIPPING_FROM_CENTS)
        self.assertEqual(cart.shipping(), SHIPPING_CENTS)
        self.assertEqual(cart.total(), 5179)

    def test_t5_save10_rounds_half_up(self):
        cart = Cart(self.catalog)
        cart.add("b")
        cart.apply_coupon("save10")
        self.assertEqual(cart.subtotal(), 25)
        self.assertEqual(cart.discount(), 3)

    def test_t1_catalog_price_reaches_the_cart(self):
        cart = Cart(self.catalog)
        cart.add("c")
        self.assertEqual(cart.subtotal(), 1999)

    def test_sku_normalisation_and_lines(self):
        cart = Cart(self.catalog)
        cart.add(" a ", 2)
        cart.add("B", 1)
        self.assertEqual(cart.lines(), [("A", 2), ("B", 1)])

    def test_qty_and_unknown_sku(self):
        cart = Cart(self.catalog)
        with self.assertRaises(ValueError):
            cart.add("a", 0)
        with self.assertRaises(ValueError):
            cart.add("a", True)
        with self.assertRaises(KeyError):
            cart.add("missing")

    def test_remove_and_zero_line_disappears(self):
        cart = Cart(self.catalog)
        cart.add("a", 2)
        cart.remove("A", 1)
        self.assertEqual(cart.lines(), [("A", 1)])
        cart.remove("a")
        self.assertEqual(cart.lines(), [])
        with self.assertRaises(ValueError):
            cart.remove("a")

    def test_coupons_and_freeship(self):
        cart = Cart(self.catalog)
        cart.add("b")
        cart.apply_coupon("FREESHIP")
        cart.apply_coupon("freeship")
        self.assertEqual(cart.shipping(), 0)
        self.assertEqual(cart.discount(), 0)
        with self.assertRaises(ValueError):
            cart.apply_coupon("NOPE")

    def test_empty_cart_has_no_shipping(self):
        self.assertEqual(Cart(self.catalog).shipping(), 0)

    def test_free_shipping_uses_discounted_subtotal(self):
        pricey = catalog_with(("x", "50.00"))
        cart = Cart(pricey)
        cart.add("x")
        self.assertEqual(cart.shipping(), 0)
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.subtotal() - cart.discount(), 4500)
        self.assertEqual(cart.shipping(), SHIPPING_CENTS)


class TestDailyReport(unittest.TestCase):
    def test_t6_one_day_once_and_singular_order(self):
        orders = [
            {"date": "2026-01-05", "total_cents": 100},
            {"date": "2026-01-04", "total_cents": 250},
            {"date": "2026-01-05", "total_cents": -5},
        ]
        lines = daily_report(orders)
        self.assertEqual(
            lines,
            [
                "2026-01-04: 1 order, 2.50",
                "2026-01-05: 2 orders, 0.95",
            ],
        )

    def test_t2_refund_in_the_daily_report(self):
        lines = daily_report([{"date": "2026-02-01", "total_cents": -5}])
        self.assertEqual(lines, ["2026-02-01: 1 order, -0.05"])

    def test_empty_and_input_not_modified(self):
        self.assertEqual(daily_report([]), [])
        orders = [{"date": "2026-03-02", "total_cents": 10},
                  {"date": "2026-03-01", "total_cents": 10}]
        snapshot = [dict(item) for item in orders]
        daily_report(orders)
        self.assertEqual(orders, snapshot)


if __name__ == "__main__":
    unittest.main()
