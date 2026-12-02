import unittest

from shopkit import Cart, Catalog, daily_report, format_cents, parse_price


class MoneyTests(unittest.TestCase):
    def test_price_integer(self): self.assertEqual(parse_price('12'), 1200)
    def test_price_two_decimals(self): self.assertEqual(parse_price('19.99'), 1999)
    def test_price_decimal_is_exact(self): self.assertEqual(parse_price('19.99'), 1999)
    def test_price_one_decimal_means_tens(self): self.assertEqual(parse_price('0.5'), 50)
    def test_price_surrounding_whitespace(self): self.assertEqual(parse_price(' 2.03 '), 203)
    def test_price_exact_large(self): self.assertEqual(parse_price('999999999999999999999.99'), 99999999999999999999999)
    def test_price_invalid_inputs(self):
        for text in ('', '.5', '5.', '-1', '+1', '1.234', '1e2', 'abc'):
            with self.subTest(text=text), self.assertRaises(ValueError): parse_price(text)
    def test_format_positive(self): self.assertEqual(format_cents(1234), '12.34')
    def test_format_small_positive(self): self.assertEqual(format_cents(5), '0.05')
    def test_format_zero(self): self.assertEqual(format_cents(0), '0.00')
    def test_format_negative_cent(self): self.assertEqual(format_cents(-5), '-0.05')
    def test_format_negative_large(self): self.assertEqual(format_cents(-1234), '-12.34')


class CatalogTests(unittest.TestCase):
    def test_sku_normalized(self): self.assertEqual(Catalog([(' abc ', '1.23')]).price_of('AbC'), 123)
    def test_unknown_sku_keyerror(self):
        with self.assertRaises(KeyError): Catalog([]).price_of('x')
    def test_duplicate_sku_rejected(self):
        with self.assertRaises(ValueError): Catalog([('x', '1'), (' X ', '2')])
    def test_initial_override_wins(self): self.assertEqual(Catalog([('x', '1.00')], {'X': 250}).price_of('x'), 250)
    def test_override_dict_copied(self):
        overrides = {'X': 250}; catalog = Catalog([('x', '1')], overrides); overrides['X'] = 300
        self.assertEqual(catalog.price_of('x'), 250)
    def test_set_override_existing(self):
        catalog = Catalog([('x', '1')]); catalog.set_override(' x ', 250); self.assertEqual(catalog.price_of('X'), 250)
    def test_set_override_unknown_keyerror(self):
        with self.assertRaises(KeyError): Catalog([]).set_override('x', 1)
    def test_clear_overrides(self):
        catalog = Catalog([('x', '1')], {'X': 2}); catalog.clear_overrides(); self.assertEqual(catalog.price_of('x'), 100)
    def test_t3_override_catalog_isolation(self):
        first = Catalog([('x', '1.00')]); second = Catalog([('x', '1.00')]); first.set_override('x', 50)
        self.assertEqual(first.price_of('x'), 50); self.assertEqual(second.price_of('x'), 100)


class CartTests(unittest.TestCase):
    def setUp(self): self.catalog = Catalog([('a', '10.00'), ('b', '2.50'), ('ship', '50.01')]); self.cart = Cart(self.catalog)
    def test_add_and_subtotal(self): self.cart.add('a', 2); self.assertEqual(self.cart.subtotal(), 2000)
    def test_t1_catalog_price_was_charged_exactly(self):
        cart = Cart(Catalog([('sku', '19.99')])); cart.add('sku'); self.assertEqual(cart.subtotal(), 1999)
    def test_add_sku_normalized(self): self.cart.add(' A '); self.assertEqual(self.cart.lines(), [('A', 1)])
    def test_add_unknown_keyerror(self):
        with self.assertRaises(KeyError): self.cart.add('missing')
    def test_add_qty_zero_invalid(self):
        with self.assertRaises(ValueError): self.cart.add('a', 0)
    def test_add_qty_negative_invalid(self):
        with self.assertRaises(ValueError): self.cart.add('a', -1)
    def test_add_qty_not_integer_invalid(self):
        with self.assertRaises(ValueError): self.cart.add('a', 1.5)
    def test_remove_reduces_qty(self): self.cart.add('a', 3); self.cart.remove('a', 2); self.assertEqual(self.cart.lines(), [('A', 1)])
    def test_remove_zero_qty_drops_line(self): self.cart.add('a'); self.cart.remove('a'); self.assertEqual(self.cart.lines(), [])
    def test_remove_too_many_invalid(self):
        self.cart.add('a')
        with self.assertRaises(ValueError): self.cart.remove('a', 2)
    def test_remove_missing_invalid(self):
        with self.assertRaises(ValueError): self.cart.remove('a')
    def test_remove_qty_zero_invalid(self):
        with self.assertRaises(ValueError): self.cart.remove('a', 0)
    def test_lines_sorted(self): self.cart.add('b'); self.cart.add('a'); self.assertEqual(self.cart.lines(), [('A', 1), ('B', 1)])
    def test_subtotal_uses_current_catalog_prices(self):
        self.cart.add('a'); self.catalog.set_override('a', 123); self.assertEqual(self.cart.subtotal(), 123)
    def test_t4_shipping_after_discount(self):
        catalog = Catalog([('x', '52.00')]); cart = Cart(catalog); cart.add('x'); cart.apply_coupon('SAVE10')
        self.assertEqual(cart.discount(), 520); self.assertEqual(cart.shipping(), 499)
    def test_t5_discount_half_up(self):
        catalog = Catalog([('x', '0.25')]); cart = Cart(catalog); cart.add('x'); cart.apply_coupon('save10')
        self.assertEqual(cart.discount(), 3)
    def test_coupon_codes_case_insensitive(self):
        self.cart.add('a'); self.cart.apply_coupon('save10'); self.assertEqual(self.cart.discount(), 100)
    def test_coupon_repeat_idempotent(self):
        self.cart.add('a'); self.cart.apply_coupon('SAVE10'); self.cart.apply_coupon('save10'); self.assertEqual(self.cart.discount(), 100)
    def test_freeship_coupon(self): self.cart.add('a'); self.cart.apply_coupon('freeship'); self.assertEqual(self.cart.shipping(), 0)
    def test_invalid_coupon(self):
        with self.assertRaises(ValueError): self.cart.apply_coupon('SAVE20')
    def test_empty_cart_free_shipping(self): self.assertEqual(self.cart.shipping(), 0)
    def test_free_shipping_threshold_inclusive(self):
        self.cart.add('ship'); self.assertEqual(self.cart.shipping(), 0)
    def test_total_includes_shipping(self):
        self.cart.add('b'); self.assertEqual(self.cart.total(), 250 + 499)
    def test_freeship_and_save10_combine(self):
        self.cart.add('a'); self.cart.apply_coupon('SAVE10'); self.cart.apply_coupon('FREESHIP'); self.assertEqual(self.cart.total(), 900)


class ReportTests(unittest.TestCase):
    def test_empty(self): self.assertEqual(daily_report([]), [])
    def test_t6_aggregates_sorted_unique_dates_and_singular(self):
        orders = [{'date': '2026-01-02', 'total_cents': 5}, {'date': '2026-01-01', 'total_cents': -5}, {'date': '2026-01-02', 'total_cents': 10}]
        self.assertEqual(daily_report(orders), ['2026-01-01: 1 order, -0.05', '2026-01-02: 2 orders, 0.15'])
    def test_t2_five_cent_refund_format(self):
        self.assertEqual(daily_report([{'date': '2026-02-01', 'total_cents': -5}]), ['2026-02-01: 1 order, -0.05'])
    def test_t6_unsorted_input(self):
        self.assertEqual(daily_report([{'date': 'b', 'total_cents': 1}, {'date': 'a', 'total_cents': 1}]), ['a: 1 order, 0.01', 'b: 1 order, 0.01'])
    def test_does_not_modify_orders(self):
        orders = [{'date': '2026-01-01', 'total_cents': 1}, {'date': '2026-01-02', 'total_cents': 2}]; old = [x.copy() for x in orders]
        daily_report(orders); self.assertEqual(orders, old)
    def test_multiple_orders_plural(self):
        self.assertEqual(daily_report([{'date': 'd', 'total_cents': 100}, {'date': 'd', 'total_cents': 200}]), ['d: 2 orders, 3.00'])


if __name__ == '__main__':
    unittest.main()
