import subprocess
import sys
import unittest

from corelib import CycleError, TokenBucket, compare_versions, parse_csv_line, split_amount, topo_sort, wrap_text


class TopologyTests(unittest.TestCase):
    def test_smallest_reconsidered_after_each_node(self):
        self.assertEqual(topo_sort({'c': [], 'b': ['a'], 'a': []}), ['a', 'b', 'c'])

    def test_dependency_only_and_duplicates(self):
        subprocess.run([sys.executable, '-c',
                        "from corelib import topo_sort; assert topo_sort({'z': ['a', 'a'], 'b': {'a'}}) == ['a','b','z']"],
                       check=True, timeout=3)

    def test_no_mutation(self):
        deps = {3: [1, 1], 1: (), 2: {1}}
        self.assertEqual(topo_sort(deps), [1, 2, 3])
        self.assertEqual(deps, {3: [1, 1], 1: (), 2: {1}})

    def test_empty(self):
        self.assertEqual(topo_sort({}), [])

    def check_cycle(self, deps):
        subprocess.run([sys.executable, '-c',
                        'from corelib import CycleError, topo_sort\n'
                        f'try: topo_sort({deps!r})\n'
                        'except CycleError: pass\nelse: raise AssertionError("cycle accepted")'],
                       check=True, timeout=3)

    def test_cycle(self):
        self.check_cycle({0: [], 1: [2], 2: [1]})

    def test_self_cycle(self):
        self.check_cycle({'x': ['x']})

    def test_cycle_error_type(self):
        self.assertTrue(issubclass(CycleError, ValueError))


class CSVTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(parse_csv_line(''), [''])

    def test_final_comma(self):
        self.assertEqual(parse_csv_line('a,,'), ['a', '', ''])

    def test_leading_comma(self):
        self.assertEqual(parse_csv_line(',a'), ['', 'a'])

    def test_spaces_preserved(self):
        self.assertEqual(parse_csv_line(' a ,  b '), [' a ', '  b '])

    def test_quoted_comma_and_empty(self):
        self.assertEqual(parse_csv_line('"a,b",""'), ['a,b', ''])

    def test_escaped_doubled_quotes(self):
        self.assertEqual(parse_csv_line('"x""y",""""'), ['x"y', '"'])

    def test_unterminated(self):
        for text in ['"', 'a,"x', '"x""']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_csv_line(text)

    def test_after_quote(self):
        with self.assertRaises(ValueError):
            parse_csv_line('"x" ,y')

    def test_embedded_quote(self):
        for text in ['a"b"', ' "a"']:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_csv_line(text)


class VersionTests(unittest.TestCase):
    def test_core_numeric(self):
        for a, b in [('10.0.0', '2.9.9'), ('1.10.0', '1.2.9'), ('1.2.10', '1.2.3')]:
            with self.subTest(a=a, b=b):
                self.assertEqual(compare_versions(a, b), 1)
                self.assertEqual(compare_versions(b, a), -1)

    def test_release_higher_than_prerelease(self):
        self.assertEqual(compare_versions('1.0.0-rc.1', '1.0.0'), -1)

    def test_numeric_prerelease(self):
        self.assertEqual(compare_versions('1.0.0-rc.10', '1.0.0-rc.2'), 1)

    def test_numeric_below_nonnumeric(self):
        self.assertEqual(compare_versions('1.0.0-99', '1.0.0-0-'), -1)

    def test_ascii_and_prefix(self):
        self.assertEqual(compare_versions('1.0.0-A', '1.0.0-a'), -1)
        self.assertEqual(compare_versions('1.0.0-a', '1.0.0-a.1'), -1)

    def test_first_hyphen_and_equality(self):
        self.assertEqual(compare_versions('0.0.0---.01rc', '0.0.0---.01rc'), 0)

    def test_very_large_component(self):
        self.assertEqual(compare_versions('1' + '0' * 5000 + '.0.0', '9' * 5000 + '.0.0'), 1)

    def test_version_validation(self):
        for text in ['1.0', '1.0.0.0', '01.0.0', '1.00.0', '1.0.00', '1.0.x',
                     '1.0.0-', '1.0.0-x..a', '1.0.0-rc.00', '1.0.0-x_y', '1.0.0-x+1',
                     ' 1.0.0', '１.0.0', '1.0.0-é', None]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                compare_versions('1.0.0', text)


class BucketTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.clock = lambda: self.now

    def test_starts_full(self):
        bucket = TokenBucket(3, 0, self.clock)
        self.assertTrue(bucket.allow(3))
        self.assertFalse(bucket.allow())

    def test_fractional_refill(self):
        bucket = TokenBucket(2, 2, self.clock)
        self.assertTrue(bucket.allow(2))
        self.now = 0.5
        self.assertTrue(bucket.allow())
        self.assertFalse(bucket.allow())
        self.now = 0.75
        self.assertTrue(bucket.allow(0.5))

    def test_refill_is_capped(self):
        bucket = TokenBucket(1, 2, self.clock)
        self.now = 20
        self.assertTrue(bucket.allow())
        self.assertFalse(bucket.allow())

    def test_denial_preserves_balance(self):
        bucket = TokenBucket(2, 1, self.clock)
        self.assertTrue(bucket.allow())
        self.assertFalse(bucket.allow(2))
        self.assertTrue(bucket.allow())

    def test_cost_above_capacity(self):
        bucket = TokenBucket(2, 2, self.clock)
        self.now = 100
        self.assertFalse(bucket.allow(3))
        self.assertTrue(bucket.allow(2))

    def test_denial_then_refill_not_double_counted(self):
        bucket = TokenBucket(2, 1, self.clock)
        self.assertTrue(bucket.allow(2))
        self.now = 0.5
        self.assertFalse(bucket.allow())
        self.now = 0.75
        self.assertFalse(bucket.allow())
        self.now = 1
        self.assertTrue(bucket.allow())

    def test_invalid_constructor(self):
        for capacity, rate in [(0, 1), (-1, 1), (1, -1), ('1', 1), (1, None)]:
            with self.subTest(capacity=capacity, rate=rate), self.assertRaises(ValueError):
                TokenBucket(capacity, rate, self.clock)

    def test_invalid_cost(self):
        bucket = TokenBucket(2, 1, self.clock)
        for cost in [0, -1, '1', float('nan')]:
            with self.subTest(cost=cost), self.assertRaises(ValueError):
                bucket.allow(cost)
        self.assertTrue(bucket.allow(2))


class SplitTests(unittest.TestCase):
    def test_tie(self):
        self.assertEqual(split_amount(100, [1, 1, 1]), [34, 33, 33])

    def test_largest_fraction(self):
        self.assertEqual(split_amount(5, [2, 4, 5]), [1, 2, 2])
        self.assertEqual(split_amount(2, [1, 3, 1]), [1, 1, 0])

    def test_zero_weight_and_total(self):
        self.assertEqual(split_amount(8, [0, 1, 0]), [0, 8, 0])
        self.assertEqual(split_amount(0, [1, 2]), [0, 0])

    def test_arbitrarily_large(self):
        n = 10**5000
        self.assertEqual(split_amount(3*n + 1, [n, n, n]), [n + 1, n, n])

    def test_invalid_total(self):
        for value in [-1, 2.0, '3']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                split_amount(value, [1])

    def test_invalid_weights(self):
        for weights in [[], [0, 0], [1, -1], [1, 0.5], (1,), None]:
            with self.subTest(weights=weights), self.assertRaises(ValueError):
                split_amount(5, weights)


class WrapTests(unittest.TestCase):
    def test_normalized_whitespace(self):
        self.assertEqual(wrap_text(' a\t b\n\u2003c  ', 5), ['a b c'])

    def test_space_counts_toward_width(self):
        self.assertEqual(wrap_text('ab cd e', 4), ['ab', 'cd e'])

    def test_exact_fit(self):
        self.assertEqual(wrap_text('ab cd e', 5), ['ab cd', 'e'])

    def test_long_words_unbroken_and_alone(self):
        self.assertEqual(wrap_text('abcdef xy abcde z', 3), ['abcdef', 'xy', 'abcde', 'z'])

    def test_empty(self):
        self.assertEqual(wrap_text('', 1), [])
        self.assertEqual(wrap_text('\r\n \t', 1), [])

    def test_invalid_width_even_when_empty(self):
        with self.assertRaises(ValueError):
            wrap_text('', 0)
