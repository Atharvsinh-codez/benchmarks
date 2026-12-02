import unittest

from shopkit import Cart, Catalog, daily_report, format_cents, parse_price
from shopkit.cart import FREE_SHIPPING_FROM_CENTS, SHIPPING_CENTS


class MoneyTests(unittest.TestCase):
    def test_t1_catalog_price_exact(self):
        cart = Cart(Catalog([('sku', '19.99')]))
        cart.add('sku')
        self.assertEqual(cart.subtotal(), 1999)

    def test_price_valid_forms(self):
        for text, cents in [('5', 500), ('0.5', 50), ('0.05', 5), (' \t001.09\n', 109), ('0', 0)]:
            with self.subTest(text=text):
                self.assertEqual(parse_price(text), cents)

    def test_invalid_price_formats(self):
        for text in ['-1', '+1', '1.234', '', '.5', '5.', '1e2', '1_2', '1 .2', 'nan', '1.2.3']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_price(text)

    def test_very_large_price(self):
        self.assertEqual(parse_price('1' + '0'*5000 + '.95'), 10**5002 + 95)

    def test_very_large_format(self):
        self.assertEqual(format_cents(-(10**5002 + 95)), '-1' + '0'*5000 + '.95')

    def test_format_cents(self):
        for cents, text in [(5, '0.05'), (0, '0.00'), (1234, '12.34'), (-5, '-0.05'),
                            (-1234, '-12.34'), (-100, '-1.00')]:
            with self.subTest(cents=cents):
                self.assertEqual(format_cents(cents), text)


class CatalogTests(unittest.TestCase):
    def test_t3_catalog_instances_do_not_share_overrides(self):
        first = Catalog([('a', '2')])
        second = Catalog([('a', '3')])
        first.set_override('a', 100)
        self.assertEqual(first.price_of('a'), 100)
        self.assertEqual(second.price_of('a'), 300)

    def test_rows_are_iterable_and_skus_normalized(self):
        store = Catalog(iter([(' ab ', '2.10')]))
        self.assertEqual(store.price_of(' Ab\t'), 210)

    def test_duplicate_sku(self):
        with self.assertRaises(ValueError):
            Catalog([('x', '1'), (' X ', '2')])

    def test_supplied_overrides_copied_both_directions(self):
        overrides = {'X': 99}
        store = Catalog([('x', '3')], overrides=overrides)
        self.assertEqual(store.price_of('x'), 99)
        overrides['X'] = 88
        self.assertEqual(store.price_of('x'), 99)
        store.set_override('x', 3)
        self.assertEqual(overrides, {'X': 88})

    def test_supplied_override_keys_normalized(self):
        self.assertEqual(Catalog([('x', '1')], {' x ': 8}).price_of('X'), 8)

    def test_unknown_sku(self):
        store = Catalog([('x', '1')])
        with self.assertRaises(KeyError):
            store.price_of('y')
        with self.assertRaises(KeyError):
            store.set_override(' Y ', 5)
        with self.assertRaises(KeyError):
            store.price_of('y')

    def test_clear_overrides(self):
        store = Catalog([('x', '1'), ('y', '2')], {'X': 5})
        store.set_override(' Y ', 0)
        self.assertEqual(store.price_of('y'), 0)
        store.clear_overrides()
        store.clear_overrides()
        self.assertEqual((store.price_of('x'), store.price_of('y')), (100, 200))


class CartTests(unittest.TestCase):
    def setUp(self):
        self.store = Catalog([('a', '0.25'), ('b', '52'), ('exact', '50'), ('threshold', '55.56')])
        self.cart = Cart(self.store)

    def test_t4_shipping_after_discount(self):
        self.cart.add('b')
        self.assertEqual(self.cart.shipping(), 0)
        self.cart.apply_coupon('SAVE10')
        self.assertEqual(self.cart.discount(), 520)
        self.assertEqual(self.cart.shipping(), SHIPPING_CENTS)
        self.assertEqual(self.cart.total(), 4680 + SHIPPING_CENTS)

    def test_t5_discount_rounds_half_up(self):
        self.cart.add('a')
        self.cart.apply_coupon('SAVE10')
        self.assertEqual(self.cart.discount(), 3)

    def test_discount_large_exact_integer(self):
        self.store.set_override('a', 10**80 + 5)
        self.cart.add('a')
        self.cart.apply_coupon('SAVE10')
        self.assertEqual(self.cart.discount(), 10**79 + 1)

    def test_discount_negative_half_up(self):
        self.store.set_override('a', -25)
        self.cart.add('a')
        self.cart.apply_coupon('SAVE10')
        self.assertEqual(self.cart.discount(), -3)

    def test_subtotal_uses_current_price(self):
        self.cart.add('a', 2)
        self.assertEqual(self.cart.subtotal(), 50)
        self.store.set_override('a', 90)
        self.assertEqual(self.cart.subtotal(), 180)
        self.store.clear_overrides()
        self.assertEqual(self.cart.subtotal(), 50)

    def test_add_normalizes_and_merges(self):
        self.cart.add(' b ')
        self.cart.add('a', 2)
        self.cart.add(' A\n')
        self.assertEqual(self.cart.lines(), [('A', 3), ('B', 1)])

    def test_add_invalid_quantity(self):
        for value in [0, -1, 1.2, '2', None]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.cart.add('a', value)
        self.assertEqual(self.cart.lines(), [])

    def test_add_unknown(self):
        with self.assertRaises(KeyError):
            self.cart.add('not in catalog')
        self.assertEqual(self.cart.lines(), [])

    def test_remove_normalizes(self):
        self.cart.add('a', 3)
        self.cart.remove(' A ', 2)
        self.assertEqual(self.cart.lines(), [('A', 1)])

    def test_remove_zero_line(self):
        self.cart.add('a')
        self.cart.remove('a')
        self.assertEqual(self.cart.lines(), [])
        self.assertEqual(self.cart.shipping(), 0)

    def test_remove_too_many_or_missing(self):
        self.cart.add('a')
        for sku, qty in [('a', 2), ('b', 1), ('unknown', 1)]:
            with self.subTest(sku=sku), self.assertRaises(ValueError):
                self.cart.remove(sku, qty)
        self.assertEqual(self.cart.lines(), [('A', 1)])

    def test_remove_invalid_quantity(self):
        self.cart.add('a', 2)
        for qty in [0, -1, 1.0, None]:
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                self.cart.remove('a', qty)
        self.assertEqual(self.cart.lines(), [('A', 2)])

    def test_coupons_case_insensitive_stack_idempotently(self):
        self.cart.add('a')
        for code in ['sAve10', 'SAVE10', 'freeSHIP', 'FREESHIP']:
            self.cart.apply_coupon(code)
        self.assertEqual(self.cart.discount(), 3)
        self.assertEqual(self.cart.shipping(), 0)
        self.assertEqual(self.cart.total(), 22)

    def test_unknown_coupon(self):
        for code in ['SAVE20', '', ' SAVE10 ', None]:
            with self.subTest(code=code), self.assertRaises(ValueError):
                self.cart.apply_coupon(code)

    def test_empty_cart(self):
        self.assertEqual((self.cart.subtotal(), self.cart.discount(), self.cart.shipping(), self.cart.total()), (0,)*4)

    def test_free_shipping_at_exact_boundary(self):
        self.cart.add('exact')
        self.assertEqual(self.cart.subtotal(), FREE_SHIPPING_FROM_CENTS)
        self.assertEqual(self.cart.shipping(), 0)

    def test_free_shipping_at_discounted_boundary(self):
        self.cart.add('threshold')
        self.cart.apply_coupon('SAVE10')
        self.assertEqual(self.cart.total(), FREE_SHIPPING_FROM_CENTS)


class ReportTests(unittest.TestCase):
    def test_t2_negative_refund_reported_correctly(self):
        self.assertEqual(daily_report([{'date': '2026-01-04', 'total_cents': -5}]),
                         ['2026-01-04: 1 order, -0.05'])

    def test_t6_dates_merged_sorted_and_singular(self):
        orders = [{'date': day, 'total_cents': cents} for day, cents in
                  [('2026-01-06', 100), ('2026-01-04', 9), ('2026-01-06', 90)]]
        self.assertEqual(daily_report(orders), ['2026-01-04: 1 order, 0.09', '2026-01-06: 2 orders, 1.90'])

    def test_report_does_not_mutate_orders(self):
        orders = [{'date': day, 'total_cents': cents} for day, cents in
                  [('2026-01-07', 200), ('2026-01-06', 100), ('2026-01-07', -5)]]
        original = [row.copy() for row in orders]
        self.assertEqual(daily_report(orders)[1], '2026-01-07: 2 orders, 1.95')
        self.assertEqual(orders, original)

    def test_report_empty(self):
        self.assertEqual(daily_report([]), [])
