import unittest

from shopkit import Cart, Catalog, daily_report, format_cents, parse_price
from shopkit.cart import FREE_SHIPPING_FROM_CENTS, SHIPPING_CENTS


def order(date, cents):
    return {"date": date, "total_cents": cents}


class MoneyTests(unittest.TestCase):
    def test_t1_catalog_price_is_not_truncated(self):
        catalog = Catalog([("A", "19.99")])
        cart = Cart(catalog)
        cart.add("A")
        self.assertEqual(catalog.price_of("A"), 1999)
        self.assertEqual(cart.subtotal(), 1999)

    def test_t2_negative_refund_uses_absolute_cents(self):
        self.assertEqual(format_cents(-5), "-0.05")
        self.assertEqual(daily_report([order("2026-01-05", -5)]), ["2026-01-05: 1 order, -0.05"])

    def test_parse_one_fractional_digit(self):
        self.assertEqual(parse_price("0.5"), 50)

    def test_parse_whole_with_leading_zeros_and_whitespace(self):
        self.assertEqual(parse_price("\t 0005 \n"), 500)

    def test_parse_minimum_fraction(self):
        self.assertEqual(parse_price("0.01"), 1)

    def test_unicode_decimal_digits(self):
        self.assertEqual(parse_price("١٩.٩٩"), 1999)
        with self.assertRaises(ValueError):
            parse_price("²")

    def test_reject_invalid_prices(self):
        for text in ("+1", "-1", "12.342", "", " \t", ".5", "5.", "1e2", "1_000", "1 .00", "1. 0", "1.2.3", None):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_price(text)

    def test_prices_beyond_float_precision(self):
        self.assertEqual(parse_price("9007199254740993.99"), 900719925474099399)

    def test_prices_beyond_decimal_conversion_limit(self):
        text = "1" + "0" * 5000 + ".06"
        self.assertEqual(parse_price(text), 10**5002 + 6)
        self.assertEqual(format_cents(-(10**5002 + 6)), "-" + text)

    def test_positive_and_zero_format(self):
        for cents, display in ((1234, "12.34"), (5, "0.05"), (0, "0.00"), (500, "5.00")):
            with self.subTest(cents=cents):
                self.assertEqual(format_cents(cents), display)

    def test_negative_dollars_format(self):
        self.assertEqual(format_cents(-1234), "-12.34")
        self.assertEqual(format_cents(-100), "-1.00")


class CatalogTests(unittest.TestCase):
    def test_t3_default_catalogs_do_not_share_overrides(self):
        first = Catalog([("sku", "3")])
        second = Catalog([("sku", "4")])
        first.set_override("sku", 125)
        self.assertEqual(first.price_of("sku"), 125)
        self.assertEqual(second.price_of("sku"), 400)

    def test_catalog_accepts_iterable_and_normalizes_skus(self):
        self.assertEqual(Catalog(iter([(" sKu  ", "2")])).price_of("\tskU "), 200)

    def test_reject_normalized_duplicate(self):
        with self.assertRaises(ValueError):
            Catalog([("sku", "3"), (" SKU ", "4")])

    def test_supplied_map_copied_for_reads_and_writes(self):
        source = {"SKU": 200}
        first = Catalog([("sku", "3")], source)
        second = Catalog([("sku", "3")], source)
        source["SKU"] = 99
        self.assertEqual(first.price_of("sku"), 200)
        first.set_override("sku", 123)
        self.assertEqual(source, {"SKU": 99})
        self.assertEqual(second.price_of("sku"), 200)

    def test_normalize_initial_overrides(self):
        self.assertEqual(Catalog([("x", "3")], {" x ": 0}).price_of("X"), 0)

    def test_set_override_on_unknown_sku(self):
        with self.assertRaises(KeyError):
            Catalog([], {}).set_override("missing", 100)

    def test_unknown_even_if_initial_override_was_supplied(self):
        with self.assertRaises(KeyError):
            Catalog([], {"X": 100}).price_of("x")

    def test_clear_overrides(self):
        source = {"X": 150}
        catalog = Catalog([("x", "3"), ("y", "4")], source)
        catalog.set_override("Y", 60)
        catalog.clear_overrides()
        catalog.clear_overrides()
        self.assertEqual([catalog.price_of("x"), catalog.price_of("y")], [300, 400])
        self.assertEqual(source, {"X": 150})


class CartTests(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog([("a", "52"), ("b", "0.25"), ("c", "50"),
                                ("d", "55.56"), ("e", "55.55")], {})
        self.cart = Cart(self.catalog)

    def test_t4_shipping_after_discount(self):
        self.cart.add("A")
        self.cart.apply_coupon("SAVE10")
        self.assertEqual(self.cart.subtotal(), 5200)
        self.assertEqual(self.cart.discount(), 520)
        self.assertEqual(self.cart.shipping(), SHIPPING_CENTS)
        self.assertEqual(self.cart.total(), 5179)

    def test_t5_save10_rounds_half_up(self):
        self.cart.add("B")
        self.cart.apply_coupon("SAVE10")
        self.assertEqual(self.cart.discount(), 3)

    def test_add_normalizes_merges_and_sorts(self):
        self.cart.add(" b ", 2)
        self.cart.add("a")
        self.cart.add("B", 3)
        self.assertEqual(self.cart.lines(), [("A", 1), ("B", 5)])

    def test_add_requires_known_sku(self):
        with self.assertRaises(KeyError):
            self.cart.add("  missing  ")
        self.assertEqual(self.cart.lines(), [])

    def test_add_bad_quantity_does_not_change_line(self):
        self.cart.add("A")
        for qty in (0, -1, 1.5, "1", None):
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                self.cart.add("A", qty)
        self.assertEqual(self.cart.lines(), [("A", 1)])

    def test_remove_requires_positive_integer(self):
        self.cart.add("A", 2)
        for qty in (0, -1, 1.5, "1", None):
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                self.cart.remove("A", qty)
        self.assertEqual(self.cart.lines(), [("A", 2)])

    def test_remove_cannot_overshoot(self):
        self.cart.add("A", 2)
        with self.assertRaises(ValueError):
            self.cart.remove("A", 3)
        self.assertEqual(self.cart.lines(), [("A", 2)])

    def test_remove_missing_sku(self):
        with self.assertRaises(ValueError):
            self.cart.remove("missing")
        self.assertEqual(self.cart.lines(), [])

    def test_remove_normalizes_and_drops_empty_line(self):
        self.cart.add("A", 3)
        self.cart.remove(" a ", 2)
        self.assertEqual(self.cart.lines(), [("A", 1)])
        self.cart.remove(" A ")
        self.assertEqual(self.cart.lines(), [])

    def test_subtotal_uses_current_prices(self):
        self.cart.add("B", 2)
        self.assertEqual(self.cart.subtotal(), 50)
        self.catalog.set_override("B", 13)
        self.assertEqual(self.cart.subtotal(), 26)
        self.catalog.clear_overrides()
        self.assertEqual(self.cart.subtotal(), 50)

    def test_coupon_case_and_idempotence(self):
        self.cart.add("A")
        self.cart.apply_coupon("save10")
        self.cart.apply_coupon("sAvE10")
        self.assertEqual(self.cart.discount(), 520)

    def test_coupons_stack(self):
        self.cart.add("B")
        for code in ("save10", "FREESHIP", "freeship"):
            self.cart.apply_coupon(code)
        self.assertEqual((self.cart.discount(), self.cart.shipping(), self.cart.total()), (3, 0, 22))

    def test_unknown_coupon_raises(self):
        for code in ("SAVE", " FREESHIP ", "", None):
            with self.subTest(code=code), self.assertRaises(ValueError):
                self.cart.apply_coupon(code)

    def test_empty_cart_has_no_shipping(self):
        self.assertEqual(self.cart.shipping(), 0)
        self.cart.add("B")
        self.cart.remove("B")
        self.assertEqual(self.cart.total(), 0)

    def test_no_coupon_at_threshold(self):
        self.cart.add("C")
        self.assertEqual(self.cart.discount(), 0)
        self.assertEqual(self.cart.subtotal(), FREE_SHIPPING_FROM_CENTS)
        self.assertEqual(self.cart.shipping(), 0)

    def test_discounted_shipping_inclusive_boundary(self):
        self.cart.apply_coupon("SAVE10")
        self.cart.add("E")
        self.assertEqual(self.cart.subtotal() - self.cart.discount(), 4999)
        self.assertEqual(self.cart.shipping(), SHIPPING_CENTS)
        self.cart.remove("E")
        self.cart.add("D")
        self.assertEqual(self.cart.subtotal() - self.cart.discount(), 5000)
        self.assertEqual(self.cart.shipping(), 0)

    def test_discount_for_huge_integer_subtotals(self):
        self.catalog.set_override("B", 10**350 + 5)
        self.cart.add("B")
        self.cart.apply_coupon("SAVE10")
        self.assertEqual(self.cart.discount(), 10**349 + 1)


class ReportTests(unittest.TestCase):
    def test_t6_group_nonconsecutive_dates_and_use_singular(self):
        orders = [order("2026-01-03", 200), order("2026-01-01", 400), order("2026-01-03", -100)]
        self.assertEqual(daily_report(orders), ["2026-01-01: 1 order, 4.00", "2026-01-03: 2 orders, 1.00"])

    def test_daily_report_uses_date_order(self):
        self.assertEqual(daily_report([order("2026-12-01", 0), order("2026-01-01", 0)]),
                         ["2026-01-01: 1 order, 0.00", "2026-12-01: 1 order, 0.00"])

    def test_daily_report_leaves_inputs_intact(self):
        orders = [order("2026-01-03", 1), order("2026-01-02", 2)]
        original = [dict(row) for row in orders]
        daily_report(orders)
        self.assertEqual(orders, original)

    def test_empty_daily_report(self):
        self.assertEqual(daily_report([]), [])
