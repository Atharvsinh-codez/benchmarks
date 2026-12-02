"""Unit tests for the shopkit package."""

import copy
import unittest

import shopkit
from shopkit import Cart, Catalog, daily_report, format_cents, parse_price
from shopkit.cart import FREE_SHIPPING_FROM_CENTS, SHIPPING_CENTS


class TestShopkitMoney(unittest.TestCase):
    def test_t1_price_19_99_exact(self):
        # Ticket T1: 19.99 must be 1999 cents, not 1998
        self.assertEqual(parse_price("19.99"), 1999)
        cat = Catalog([("ITEM", "19.99")])
        cart = Cart(cat)
        cart.add("ITEM")
        self.assertEqual(cart.subtotal(), 1999)

    def test_parse_price_valid_formats_and_whitespace(self):
        self.assertEqual(parse_price("12.34"), 1234)
        self.assertEqual(parse_price("5"), 500)
        self.assertEqual(parse_price("0"), 0)
        self.assertEqual(parse_price("0.5"), 50)
        self.assertEqual(parse_price("0.05"), 5)
        self.assertEqual(parse_price("  42.10 \t\n "), 4210)

    def test_parse_price_exact_for_large_values(self):
        big = "99999999999999999999999999.99"
        self.assertEqual(parse_price(big), 9999999999999999999999999999)

    def test_parse_price_invalid_inputs_raise_value_error(self):
        for bad in ("", "   ", "-5", "+5", "1.234", ".5", "5.", "1e2", "1.2.3", "1_000", "nan", "inf", "abc"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_price(bad)

    def test_t2_refund_five_cents_formatting(self):
        # Ticket T2: -5 cents must format as '-0.05', not '-1.95'
        self.assertEqual(format_cents(-5), "-0.05")
        self.assertEqual(format_cents(-1234), "-12.34")
        self.assertEqual(format_cents(-100), "-1.00")
        report = daily_report([{"date": "2026-01-05", "total_cents": -5}])
        self.assertEqual(report, ["2026-01-05: 1 order, -0.05"])

    def test_format_cents_positive_and_zero(self):
        self.assertEqual(format_cents(0), "0.00")
        self.assertEqual(format_cents(5), "0.05")
        self.assertEqual(format_cents(1234), "12.34")


class TestShopkitCatalog(unittest.TestCase):
    def test_t3_override_isolated_between_catalogs(self):
        # Ticket T3: setting override on one store's catalog must not affect another
        store_a = Catalog([("SKU1", "10.00")])
        store_b = Catalog([("SKU1", "10.00")])
        store_a.set_override("SKU1", 750)
        self.assertEqual(store_a.price_of("SKU1"), 750)
        self.assertEqual(store_b.price_of("SKU1"), 1000)

    def test_overrides_dict_is_copied_never_kept(self):
        ext = {"sku1": 800}
        cat = Catalog([("SKU1", "10.00")], overrides=ext)
        self.assertEqual(cat.price_of("sku1"), 800)
        ext["SKU1"] = 100
        ext["sku1"] = 100
        self.assertEqual(cat.price_of("SKU1"), 800)
        cat.set_override("SKU1", 500)
        self.assertEqual(ext["sku1"], 100)

    def test_duplicate_sku_raises_value_error(self):
        with self.assertRaises(ValueError):
            Catalog([("abc", "1.00"), (" ABC ", "2.00")])

    def test_case_insensitive_and_whitespace_stripped_skus(self):
        cat = Catalog([("  AbC  ", "4.50")])
        self.assertEqual(cat.price_of("abc"), 450)
        self.assertEqual(cat.price_of(" ABC "), 450)

    def test_unknown_sku_raises_key_error(self):
        cat = Catalog([("A", "1.00")])
        with self.assertRaises(KeyError):
            cat.price_of("MISSING")
        with self.assertRaises(KeyError):
            cat.set_override("MISSING", 50)

    def test_clear_overrides_method(self):
        cat = Catalog([("A", "10.00"), ("B", "20.00")])
        cat.set_override("a", 500)
        cat.set_override("b", 1500)
        self.assertEqual(cat.price_of("A"), 500)
        cat.clear_overrides()
        self.assertEqual(cat.price_of("A"), 1000)
        self.assertEqual(cat.price_of("B"), 2000)


class TestShopkitCart(unittest.TestCase):
    def setUp(self):
        self.cat = Catalog([
            ("APPLE", "0.25"),
            ("JACKET", "52.00"),
            ("BOOK", "15.00"),
            ("MUG", "10.00"),
        ])

    def test_t4_shipping_after_discount(self):
        # Ticket T4: 52.00 with SAVE10 -> 46.80 after discount (< 50.00) -> shipping charged
        cart = Cart(self.cat)
        cart.add("JACKET")
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.subtotal(), 5200)
        self.assertEqual(cart.discount(), 520)
        self.assertEqual(cart.shipping(), SHIPPING_CENTS)
        self.assertEqual(cart.total(), 5200 - 520 + SHIPPING_CENTS)

    def test_t5_save10_rounds_half_up(self):
        # Ticket T5: SAVE10 on 0.25 (25 cents) -> 2.5 cents -> rounds half up to 3 cents
        cart = Cart(self.cat)
        cart.add("APPLE")
        cart.apply_coupon("SAVE10")
        self.assertEqual(cart.discount(), 3)
        self.assertEqual(cart.total(), 25 - 3 + SHIPPING_CENTS)

    def test_empty_cart_shipping_is_zero(self):
        cart = Cart(self.cat)
        self.assertEqual(cart.subtotal(), 0)
        self.assertEqual(cart.discount(), 0)
        self.assertEqual(cart.shipping(), 0)
        self.assertEqual(cart.total(), 0)

    def test_free_shipping_threshold_exact_boundary(self):
        cat = Catalog([("X", "50.00"), ("Y", "55.56"), ("Z", "55.55")])
        cart1 = Cart(cat)
        cart1.add("X")
        self.assertEqual(cart1.shipping(), 0)  # exactly FREE_SHIPPING_FROM_CENTS

        cart2 = Cart(cat)
        cart2.add("Y")
        cart2.apply_coupon("SAVE10")
        # 5556 -> 10% is 555.6 -> 556 discount -> 5000 after discount -> free shipping
        self.assertEqual(cart2.discount(), 556)
        self.assertEqual(cart2.subtotal() - cart2.discount(), FREE_SHIPPING_FROM_CENTS)
        self.assertEqual(cart2.shipping(), 0)

        cart3 = Cart(cat)
        cart3.add("Z")
        cart3.apply_coupon("SAVE10")
        # 5555 -> 10% is 555.5 -> half up to 556 -> 4999 after discount -> shipping charged
        self.assertEqual(cart3.discount(), 556)
        self.assertEqual(cart3.subtotal() - cart3.discount(), 4999)
        self.assertEqual(cart3.shipping(), SHIPPING_CENTS)

    def test_add_and_remove_sku_normalization_and_lines_sorted(self):
        cart = Cart(self.cat)
        cart.add(" mug ", 2)
        cart.add("MUG", 1)
        cart.add("book", 1)
        self.assertEqual(cart.lines(), [("BOOK", 1), ("MUG", 3)])
        cart.remove(" mug ", 2)
        self.assertEqual(cart.lines(), [("BOOK", 1), ("MUG", 1)])
        cart.remove("MUG", 1)
        self.assertEqual(cart.lines(), [("BOOK", 1)])
        cart.remove("BOOK", 1)
        self.assertEqual(cart.lines(), [])
        self.assertEqual(cart.shipping(), 0)

    def test_add_validation_qty_and_unknown_sku(self):
        cart = Cart(self.cat)
        for bad_qty in (0, -1, 1.5, True, "1"):
            with self.assertRaises(ValueError):
                cart.add("BOOK", bad_qty)
        with self.assertRaises(KeyError):
            cart.add("NOPE", 1)

    def test_remove_validation_qty_and_insufficient_stock(self):
        cart = Cart(self.cat)
        cart.add("BOOK", 2)
        for bad_qty in (0, -1, 1.5, False):
            with self.assertRaises(ValueError):
                cart.remove("BOOK", bad_qty)
        with self.assertRaises(ValueError):
            cart.remove("BOOK", 3)
        with self.assertRaises(ValueError):
            cart.remove("MUG", 1)
        self.assertEqual(cart.lines(), [("BOOK", 2)])

    def test_coupons_case_insensitive_idempotent_combined_and_invalid(self):
        cart = Cart(self.cat)
        cart.add("BOOK", 2)  # 3000 cents
        cart.apply_coupon("save10")
        cart.apply_coupon("SAVE10")
        cart.apply_coupon("freeship")
        cart.apply_coupon("FREESHIP")
        self.assertEqual(cart.discount(), 300)
        self.assertEqual(cart.shipping(), 0)
        self.assertEqual(cart.total(), 2700)
        with self.assertRaises(ValueError):
            cart.apply_coupon("BOGUS")

    def test_subtotal_reflects_live_catalog_overrides(self):
        cart = Cart(self.cat)
        cart.add("BOOK", 2)
        self.assertEqual(cart.subtotal(), 3000)
        self.cat.set_override("BOOK", 1200)
        self.assertEqual(cart.subtotal(), 2400)
        self.cat.clear_overrides()
        self.assertEqual(cart.subtotal(), 3000)


class TestShopkitReport(unittest.TestCase):
    def test_t6_daily_report_groups_days_and_singular_order(self):
        # Ticket T6: non-adjacent same-day orders must merge, sorted by date, singular '1 order'
        orders = [
            {"date": "2026-01-07", "total_cents": 1000},
            {"date": "2026-01-05", "total_cents": 2500},
            {"date": "2026-01-07", "total_cents": 500},
            {"date": "2026-01-06", "total_cents": -5},
        ]
        result = daily_report(orders)
        self.assertEqual(
            result,
            [
                "2026-01-05: 1 order, 25.00",
                "2026-01-06: 1 order, -0.05",
                "2026-01-07: 2 orders, 15.00",
            ],
        )

    def test_daily_report_empty_and_does_not_mutate_input(self):
        self.assertEqual(daily_report([]), [])
        orders = [
            {"date": "2026-02-02", "total_cents": 300},
            {"date": "2026-02-01", "total_cents": 100},
        ]
        snapshot = copy.deepcopy(orders)
        result = daily_report(orders)
        self.assertEqual(orders, snapshot)
        self.assertEqual(
            result,
            [
                "2026-02-01: 1 order, 1.00",
                "2026-02-02: 1 order, 3.00",
            ],
        )


if __name__ == "__main__":
    unittest.main()
