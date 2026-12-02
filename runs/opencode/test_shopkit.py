import unittest

from shopkit import Cart, Catalog, daily_report, format_cents, parse_price
from shopkit.cart import FREE_SHIPPING_FROM_CENTS, SHIPPING_CENTS


def make_catalog():
    return Catalog([("x", "52.00"), ("y", "0.25"), ("z", "10.00")])


class MoneyTests(unittest.TestCase):
    def test_t1_catalog_price_19_99_is_1999(self):
        self.assertEqual(parse_price("19.99"), 1999)
        catalog = Catalog([("item", "19.99")])
        self.assertEqual(catalog.price_of("ITEM"), 1999)

    def test_parse_price_simple_forms(self):
        self.assertEqual(parse_price("5"), 500)
        self.assertEqual(parse_price("0.5"), 50)
        self.assertEqual(parse_price("0.05"), 5)
        self.assertEqual(parse_price("0"), 0)

    def test_parse_price_ignores_surrounding_whitespace(self):
        self.assertEqual(parse_price("  12.34\t"), 1234)

    def test_parse_price_is_exact_for_large_values(self):
        self.assertEqual(parse_price("12345678901234567890.99"),
                         1234567890123456789099)

    def test_parse_price_rejects_invalid_text(self):
        for text in ("", ".5", "5.", "1.234", "-1", "+1", "1e2", "1 2", "abc"):
            with self.assertRaises(ValueError):
                parse_price(text)

    def test_parse_price_rejects_non_strings(self):
        for value in (None, 5, 5.0, b"5"):
            with self.assertRaises(ValueError):
                parse_price(value)

    def test_t2_format_negative_cents(self):
        self.assertEqual(format_cents(-5), "-0.05")
        self.assertEqual(format_cents(-1234), "-12.34")

    def test_format_positive_and_zero(self):
        self.assertEqual(format_cents(0), "0.00")
        self.assertEqual(format_cents(5), "0.05")
        self.assertEqual(format_cents(1234), "12.34")


class CatalogTests(unittest.TestCase):
    def test_t3_override_does_not_leak_between_catalogs(self):
        first = Catalog([("a", "1.00")])
        second = Catalog([("a", "1.00")])
        first.set_override("a", 500)
        self.assertEqual(first.price_of("a"), 500)
        self.assertEqual(second.price_of("a"), 100)

    def test_default_overrides_are_not_shared(self):
        first = Catalog([("a", "1.00")])
        second = Catalog([("a", "1.00")])
        first.set_override("a", 250)
        self.assertEqual(second.price_of("a"), 100)

    def test_catalog_normalizes_skus(self):
        catalog = Catalog([(" a ", "1.00")])
        self.assertEqual(catalog.price_of(" A "), 100)
        self.assertEqual(catalog.price_of("a"), 100)

    def test_duplicate_sku_raises(self):
        with self.assertRaises(ValueError):
            Catalog([("a", "1.00"), (" A ", "2.00")])

    def test_overrides_mapping_is_copied(self):
        overrides = {"a": 300}
        catalog = Catalog([("a", "1.00")], overrides)
        overrides["a"] = 999
        self.assertEqual(catalog.price_of("a"), 300)

    def test_overrides_are_normalized_and_win(self):
        catalog = Catalog([("a", "1.00")], {" A ": 250})
        self.assertEqual(catalog.price_of("a"), 250)

    def test_set_override_unknown_sku_raises(self):
        catalog = Catalog([("a", "1.00")])
        with self.assertRaises(KeyError):
            catalog.set_override("missing", 100)

    def test_set_override_normalizes_sku(self):
        catalog = Catalog([("a", "1.00")])
        catalog.set_override(" A ", 700)
        self.assertEqual(catalog.price_of("a"), 700)

    def test_clear_overrides(self):
        catalog = Catalog([("a", "1.00")])
        catalog.set_override("a", 700)
        catalog.clear_overrides()
        self.assertEqual(catalog.price_of("a"), 100)

    def test_unknown_sku_raises_key_error(self):
        catalog = Catalog([("a", "1.00")])
        with self.assertRaises(KeyError):
            catalog.price_of("missing")


class CartTests(unittest.TestCase):
    def test_add_and_lines_are_normalized_and_sorted(self):
        cart = Cart(make_catalog())
        cart.add(" z ")
        cart.add("X", 2)
        self.assertEqual(cart.lines(), [("X", 2), ("Z", 1)])

    def test_add_rejects_bad_quantities(self):
        cart = Cart(make_catalog())
        for qty in (0, -1, 1.5, "1"):
            with self.assertRaises(ValueError):
                cart.add("x", qty)

    def test_add_unknown_sku_raises(self):
        cart = Cart(make_catalog())
        with self.assertRaises(KeyError):
            cart.add("missing")

    def test_remove_rejects_bad_quantities(self):
        cart = Cart(make_catalog())
        cart.add("x")
        for qty in (0, -1, 1.5, "1"):
            with self.assertRaises(ValueError):
                cart.remove("x", qty)

    def test_remove_more_than_present_raises(self):
        cart = Cart(make_catalog())
        cart.add("x", 2)
        with self.assertRaises(ValueError):
            cart.remove("x", 3)

    def test_remove_line_disappears_at_zero(self):
        cart = Cart(make_catalog())
        cart.add("x", 2)
        cart.remove("x", 2)
        self.assertEqual(cart.lines(), [])
        self.assertEqual(cart.subtotal(), 0)

    def test_lines_sorted_upper_case(self):
        cart = Cart(make_catalog())
        cart.add("z")
        cart.add("y")
        self.assertEqual(cart.lines(), [("Y", 1), ("Z", 1)])

    def test_subtotal_uses_current_catalog_prices(self):
        catalog = make_catalog()
        cart = Cart(catalog)
        cart.add("x")
        self.assertEqual(cart.subtotal(), 5200)
        catalog.set_override("x", 5000)
        self.assertEqual(cart.subtotal(), 5000)

    def test_t4_shipping_is_based_on_discounted_subtotal(self):
        cart = Cart(make_catalog())
        cart.add("x")
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.subtotal(), 5200)
        self.assertEqual(cart.discount(), 520)
        self.assertEqual(cart.shipping(), SHIPPING_CENTS)
        self.assertEqual(cart.total(), 5200 - 520 + SHIPPING_CENTS)

    def test_shipping_threshold_uses_discounted_amount(self):
        cart = Cart(Catalog([("x", "55.56")]))
        cart.add("x")
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.subtotal() - cart.discount(), 5000)
        self.assertEqual(cart.shipping(), 0)
        cart2 = Cart(Catalog([("x", "55.55")]))
        cart2.add("x")
        cart2.apply_coupon("SAVE10")
        self.assertLess(cart2.subtotal() - cart2.discount(),
                        FREE_SHIPPING_FROM_CENTS)
        self.assertEqual(cart2.shipping(), SHIPPING_CENTS)

    def test_t5_discount_rounds_half_up(self):
        cart = Cart(make_catalog())
        cart.add("y")  # 0.25 -> 10% = 0.025 -> 0.03
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.discount(), 3)

    def test_discount_half_up_other_values(self):
        for price, expected in (("0.24", 2), ("0.25", 3), ("0.26", 3),
                                ("0.05", 1), ("0.04", 0)):
            cart = Cart(Catalog([("p", price)]))
            cart.add("p")
            cart.apply_coupon("SAVE10")
            self.assertEqual(cart.discount(), expected, msg=price)

    def test_coupon_codes_are_case_insensitive(self):
        cart = Cart(make_catalog())
        cart.add("x")
        cart.apply_coupon("save10")
        self.assertEqual(cart.discount(), 520)
        cart.apply_coupon("FreeShip")
        self.assertEqual(cart.shipping(), 0)

    def test_applying_coupon_twice_changes_nothing(self):
        cart = Cart(make_catalog())
        cart.add("x")
        cart.apply_coupon("SAVE10")
        once = cart.discount()
        cart.apply_coupon("save10")
        self.assertEqual(cart.discount(), once)
        self.assertEqual(len(cart.coupons), 1)

    def test_unknown_coupon_raises(self):
        cart = Cart(make_catalog())
        for code in ("BOGUS", "", None, 123):
            with self.assertRaises(ValueError):
                cart.apply_coupon(code)

    def test_freeship_makes_shipping_free(self):
        cart = Cart(make_catalog())
        cart.add("y")
        self.assertEqual(cart.shipping(), SHIPPING_CENTS)
        cart.apply_coupon("FREESHIP")
        self.assertEqual(cart.shipping(), 0)

    def test_empty_cart_has_free_shipping(self):
        cart = Cart(make_catalog())
        self.assertEqual(cart.shipping(), 0)
        self.assertEqual(cart.total(), 0)

    def test_total_with_both_coupons(self):
        cart = Cart(make_catalog())
        cart.add("x")
        cart.apply_coupon("SAVE10")
        cart.apply_coupon("FREESHIP")
        self.assertEqual(cart.total(), 5200 - 520)

    def test_no_coupon_discount_is_zero(self):
        cart = Cart(make_catalog())
        cart.add("x")
        self.assertEqual(cart.discount(), 0)


class ReportTests(unittest.TestCase):
    def test_t6_report_is_sorted_and_merges_days(self):
        orders = [
            {"date": "2026-01-05", "total_cents": 12345},
            {"date": "2026-01-04", "total_cents": 100},
            {"date": "2026-01-05", "total_cents": 1},
        ]
        self.assertEqual(
            daily_report(orders),
            [
                "2026-01-04: 1 order, 1.00",
                "2026-01-05: 2 orders, 123.46",
            ],
        )

    def test_t6_report_uses_singular_for_one_order(self):
        self.assertEqual(
            daily_report([{"date": "2026-01-05", "total_cents": 12345}]),
            ["2026-01-05: 1 order, 123.45"],
        )

    def test_t2_report_formats_refunds_correctly(self):
        self.assertEqual(
            daily_report([{"date": "2026-01-05", "total_cents": -5}]),
            ["2026-01-05: 1 order, -0.05"],
        )

    def test_report_empty(self):
        self.assertEqual(daily_report([]), [])

    def test_report_does_not_modify_orders(self):
        orders = [
            {"date": "2026-01-06", "total_cents": 1},
            {"date": "2026-01-05", "total_cents": 2},
        ]
        original = [dict(order) for order in orders]
        daily_report(orders)
        self.assertEqual(orders, original)

    def test_report_multiple_days_and_plural(self):
        orders = [
            {"date": "2026-02-01", "total_cents": 100},
            {"date": "2026-01-31", "total_cents": 200},
            {"date": "2026-02-01", "total_cents": 300},
            {"date": "2026-02-01", "total_cents": 400},
        ]
        self.assertEqual(
            daily_report(orders),
            [
                "2026-01-31: 1 order, 2.00",
                "2026-02-01: 3 orders, 8.00",
            ],
        )


if __name__ == "__main__":
    unittest.main()
