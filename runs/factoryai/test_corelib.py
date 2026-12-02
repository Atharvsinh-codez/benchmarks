import subprocess
import sys
import unittest
from decimal import Decimal
from pathlib import Path

from corelib import TokenBucket, compare_versions, parse_csv_line, split_amount, topo_sort, wrap_text


class TopoTests(unittest.TestCase):
    def isolated(self, body):
        result = subprocess.run(
            [sys.executable, "-c", "from corelib import topo_sort, CycleError\n" + body],
            cwd=Path(__file__).resolve().parent, capture_output=True, text=True, timeout=2,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_empty(self):
        self.assertEqual(topo_sort({}), [])

    def test_choose_smallest_each_step(self):
        self.assertEqual(topo_sort({"a": [], "c": [], "b": ["a"]}), ["a", "b", "c"])

    def test_lexical_not_insertion_order(self):
        self.assertEqual(topo_sort({"z": [], "a": [], "m": []}), ["a", "m", "z"])

    def test_dependency_only_nodes(self):
        self.assertEqual(self.isolated("print(topo_sort({3: (2, 1)}))"), "[1, 2, 3]")

    def test_duplicates_count_once(self):
        graph = {"a": [], "b": ["a", "a"], "c": ("b", "b")}
        self.assertEqual(topo_sort(graph), ["a", "b", "c"])

    def test_does_not_mutate_input(self):
        graph = {"a": [], "b": ["a", "a"], "c": ("b",), "d": {"b", "c"}}
        topo_sort(graph)
        self.assertEqual(graph, {"a": [], "b": ["a", "a"], "c": ("b",), "d": {"b", "c"}})

    def test_self_cycle(self):
        body = "try:\n    topo_sort({'a': ['a']})\nexcept CycleError:\n    print('cycle')"
        self.assertEqual(self.isolated(body), "cycle")

    def test_cycle_after_emitting_ready_node(self):
        body = "try:\n    topo_sort({0: [], 1: [2], 2: [1, 0]})\nexcept CycleError:\n    print('cycle')"
        self.assertEqual(self.isolated(body), "cycle")

    def test_uses_less_than_for_custom_nodes(self):
        class Node:
            def __init__(self, n):
                self.n = n

            def __lt__(self, other):
                return self.n < other.n

        a, b, c = (Node(i) for i in range(3))
        self.assertEqual(topo_sort({c: set(), b: {a}, a: set()}), [a, b, c])


class CsvTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(parse_csv_line(""), [""])

    def test_trailing_empty_field(self):
        self.assertEqual(parse_csv_line("a,"), ["a", ""])

    def test_leading_and_consecutive_commas(self):
        self.assertEqual(parse_csv_line(",,a,,"), ["", "", "a", "", ""])

    def test_unquoted_spaces_are_preserved(self):
        self.assertEqual(parse_csv_line(" a , \t, b"), [" a ", " \t", " b"])

    def test_quoted_comma(self):
        self.assertEqual(parse_csv_line('a,"b,c",d'), ["a", "b,c", "d"])

    def test_double_quote_escape(self):
        self.assertEqual(parse_csv_line('"""hello""","a""b"'), ['"hello"', 'a"b'])

    def test_empty_quoted_field(self):
        self.assertEqual(parse_csv_line('"",x,""'), ["", "x", ""])

    def test_unterminated(self):
        for value in ('"a', '"', '"a""', 'a,"b,c'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_csv_line(value)

    def test_suffix_after_quote(self):
        for value in ('"a"x', '"a" ', 'a,"b"x,c'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_csv_line(value)

    def test_quote_in_unquoted_field(self):
        for value in (' a"b', 'a"b"', ' "a"'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_csv_line(value)


class VersionTests(unittest.TestCase):
    def test_major_numeric(self):
        self.assertEqual(compare_versions("2.0.0", "10.0.0"), -1)

    def test_minor_numeric(self):
        self.assertEqual(compare_versions("1.10.0", "1.2.9"), 1)

    def test_patch_numeric(self):
        self.assertEqual(compare_versions("1.0.2", "1.0.10"), -1)

    def test_release_wins(self):
        self.assertEqual(compare_versions("1.2.3", "1.2.3-z"), 1)

    def test_numeric_prerelease(self):
        self.assertEqual(compare_versions("1.2.3-rc.9", "1.2.3-rc.10"), -1)

    def test_numeric_is_below_non_numeric(self):
        self.assertEqual(compare_versions("1.2.3-2", "1.2.3--"), -1)

    def test_ascii_order_and_hyphens(self):
        self.assertEqual(compare_versions("1.2.3-RC-02", "1.2.3-rc-02"), -1)

    def test_shorter_prerelease(self):
        self.assertEqual(compare_versions("1.2.3-a.1", "1.2.3-a.1.z"), -1)

    def test_equal_valid_versions(self):
        self.assertEqual(compare_versions("0.0.0-a.0.001x", "0.0.0-a.0.001x"), 0)

    def test_invalid_core_components(self):
        for value in ("1.0", "1.0.0.0", "01.0.0", "0.01.0", "0.0.01", "1..0", "+1.0.0", "1.0.0 ", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                compare_versions("1.0.0", value)

    def test_invalid_prerelease_components(self):
        for value in ("1.0.0-", "1.0.0-.a", "1.0.0-a..b", "1.0.0-a.", "1.0.0-a.01",
                      "1.0.0-a_b", "1.0.0-é", "1.0.0-a+build"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                compare_versions(value, "1.0.0")

    def test_validates_both_even_if_core_decides_order(self):
        with self.assertRaises(ValueError):
            compare_versions("1.2.3", "9.8.7-a.03")

    def test_arbitrarily_long_decimal_components(self):
        small, large = "9" * 5000, "1" + "0" * 5000
        self.assertEqual(compare_versions(small + ".0.0", large + ".0.0"), -1)
        self.assertEqual(compare_versions("1.2.3-" + small, "1.2.3-" + large), -1)


class BucketTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0

    def make(self, capacity=3, rate=2):
        return TokenBucket(capacity, rate, lambda: self.now)

    def test_starts_full_and_default_cost_is_one(self):
        bucket = self.make()
        self.assertTrue(bucket.allow())
        self.assertTrue(bucket.allow(2))
        self.assertFalse(bucket.allow())

    def test_fractional_refill(self):
        bucket = self.make(1, 2)
        self.assertTrue(bucket.allow())
        self.now += 0.25
        self.assertTrue(bucket.allow(0.5))

    def test_no_double_refill_at_same_time(self):
        bucket = self.make(2, 1)
        self.assertTrue(bucket.allow(2))
        self.now += 1
        self.assertTrue(bucket.allow())
        self.assertFalse(bucket.allow())

    def test_denied_cost_does_not_spend_existing_tokens(self):
        bucket = self.make(4, 0)
        self.assertTrue(bucket.allow(3))
        self.assertFalse(bucket.allow(2))
        self.assertTrue(bucket.allow())

    def test_refill_is_capped(self):
        bucket = self.make(3, 10)
        self.now += 10
        self.assertTrue(bucket.allow(3))
        self.assertFalse(bucket.allow())

    def test_cost_above_capacity_always_false(self):
        bucket = self.make(2, 99)
        self.now += 10
        self.assertFalse(bucket.allow(3))
        self.assertTrue(bucket.allow(2))

    def test_denial_preserves_fractional_refill(self):
        bucket = self.make(1, 2)
        self.assertTrue(bucket.allow())
        self.now += .25
        self.assertFalse(bucket.allow())
        self.now += .25
        self.assertTrue(bucket.allow())

    def test_decimal_amounts_with_float_clock(self):
        bucket = self.make(Decimal("2.5"), Decimal("1.5"))
        self.assertTrue(bucket.allow(Decimal("2.5")))
        self.now += .5
        self.assertTrue(bucket.allow(Decimal(".75")))
        self.assertFalse(bucket.allow())

    def test_large_integer_refill_can_fill_the_bucket(self):
        bucket = self.make(3, 10**400)
        self.assertTrue(bucket.allow(3))
        self.now += .5
        self.assertTrue(bucket.allow(3))
        self.assertFalse(bucket.allow())

    def test_invalid_capacity(self):
        for cap in (0, -1, "1", None, float("nan"), float("inf")):
            with self.subTest(cap=cap), self.assertRaises(ValueError):
                self.make(cap)

    def test_invalid_refill(self):
        for rate in (-1, "2", float("nan")):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                self.make(rate=rate)

    def test_invalid_cost(self):
        bucket = self.make()
        for cost in (0, -1, "1", float("nan")):
            with self.subTest(cost=cost), self.assertRaises(ValueError):
                bucket.allow(cost)
        self.assertTrue(bucket.allow(3))


class SplitTests(unittest.TestCase):
    def test_ties_go_to_earlier_entry(self):
        self.assertEqual(split_amount(100, [1, 1, 1]), [34, 33, 33])
        self.assertEqual(split_amount(2, [1, 1, 1, 1]), [1, 1, 0, 0])

    def test_largest_fraction_not_largest_weight(self):
        self.assertEqual(split_amount(5, [1, 5, 3]), [0, 3, 2])

    def test_zero_total_and_zero_weights(self):
        self.assertEqual(split_amount(0, [0, 2, 0]), [0, 0, 0])
        self.assertEqual(split_amount(7, [0, 5, 0]), [0, 7, 0])

    def test_large_exact_integers(self):
        amount = 10**500 + 1
        weights = [10**400] * 3
        q, r = divmod(amount, 3)
        self.assertEqual(split_amount(amount, weights), [q+1]*r + [q]*(3-r))

    def test_invalid_total(self):
        for total in (-1, 1.5, "2", None):
            with self.subTest(total=total), self.assertRaises(ValueError):
                split_amount(total, [1])

    def test_invalid_weights(self):
        for weights in ([], [0, 0], (1, 2), [3, -1], [1.5], ["1"], None):
            with self.subTest(weights=weights), self.assertRaises(ValueError):
                split_amount(1, weights)


class WrapTests(unittest.TestCase):
    def test_exact_width(self):
        self.assertEqual(wrap_text("one two three", 7), ["one two", "three"])

    def test_space_counts_towards_width(self):
        self.assertEqual(wrap_text("ab cd", 4), ["ab", "cd"])

    def test_any_whitespace(self):
        self.assertEqual(wrap_text("  ab\tcd\n  e\r\nf\u2003g ", 5), ["ab cd", "e f g"])

    def test_empty_input(self):
        self.assertEqual(wrap_text("", 4), [])
        self.assertEqual(wrap_text(" \t\n", 4), [])

    def test_oversized_words_alone_without_empty_lines(self):
        self.assertEqual(wrap_text("longest a b nextlong c", 3), ["longest", "a b", "nextlong", "c"])

    def test_greedy_not_balanced(self):
        self.assertEqual(wrap_text("one two four", 7), ["one two", "four"])

    def test_invalid_width_even_with_empty_input(self):
        for width in (0, -1, .5):
            with self.subTest(width=width), self.assertRaises(ValueError):
                wrap_text("", width)
