import unittest

from corelib import CycleError, TokenBucket, compare_versions, parse_csv_line, split_amount, topo_sort, wrap_text


class CorelibTests(unittest.TestCase):
    def test_topo_dependency_only(self):
        self.assertEqual(topo_sort({"b": ["a"]}), ["a", "b"])

    def test_topo_priority(self):
        self.assertEqual(topo_sort({"c": ["b"], "b": ["a"], "z": [], "a": []}), ["a", "b", "c", "z"])

    def test_topo_duplicates(self):
        self.assertEqual(topo_sort({"b": ["a", "a"]}), ["a", "b"])

    def test_topo_cycle(self):
        with self.assertRaises(CycleError):
            topo_sort({"a": ["b"], "b": ["a"]})

    def test_topo_self_cycle(self):
        with self.assertRaises(CycleError):
            topo_sort({"a": ["a"]})

    def test_topo_does_not_mutate(self):
        deps = {"b": ["a", "a"], "a": []}
        topo_sort(deps)
        self.assertEqual(deps, {"b": ["a", "a"], "a": []})

    def test_csv_quoted_comma(self):
        self.assertEqual(parse_csv_line('"a,b",c'), ["a,b", "c"])

    def test_csv_escaped_quote(self):
        self.assertEqual(parse_csv_line('"a""b",c'), ['a"b', "c"])

    def test_csv_empty(self):
        self.assertEqual(parse_csv_line(""), [""])

    def test_csv_trailing_comma(self):
        self.assertEqual(parse_csv_line("a,"), ["a", ""])

    def test_csv_unterminated(self):
        with self.assertRaises(ValueError):
            parse_csv_line('"a')

    def test_csv_text_after_quote(self):
        with self.assertRaises(ValueError):
            parse_csv_line('"a"x')

    def test_csv_quote_in_unquoted_field(self):
        with self.assertRaises(ValueError):
            parse_csv_line('ab"cd')

    def test_csv_quote_after_comma_in_unquoted_field(self):
        with self.assertRaises(ValueError):
            parse_csv_line('a,b"c')

    def test_versions_numeric(self):
        self.assertEqual(compare_versions("1.10.0", "1.2.0"), 1)

    def test_versions_release_after_pre(self):
        self.assertEqual(compare_versions("1.0.0", "1.0.0-rc"), 1)

    def test_versions_numeric_pre(self):
        self.assertEqual(compare_versions("1.0.0-2", "1.0.0-10"), -1)

    def test_versions_numeric_before_text(self):
        self.assertEqual(compare_versions("1.0.0-2", "1.0.0-alpha"), -1)

    def test_versions_pre_length(self):
        self.assertEqual(compare_versions("1.0.0-a", "1.0.0-a.1"), -1)

    def test_versions_very_large_components(self):
        large = "9" * 5000
        self.assertEqual(compare_versions(large + ".0.0", "1.0.0"), 1)

    def test_versions_invalid_leading_zero(self):
        with self.assertRaises(ValueError):
            compare_versions("01.0.0", "1.0.0")

    def test_versions_invalid_pre(self):
        with self.assertRaises(ValueError):
            compare_versions("1.0.0-a..b", "1.0.0")

    def test_bucket_fractional_refill(self):
        now = [0.0]
        bucket = TokenBucket(1, 2, lambda: now[0])
        self.assertTrue(bucket.allow())
        now[0] = 0.25
        self.assertTrue(bucket.allow(0.5))

    def test_bucket_failed_cost_does_not_spend(self):
        now = [0.0]
        bucket = TokenBucket(2, 0, lambda: now[0])
        self.assertFalse(bucket.allow(3))
        self.assertTrue(bucket.allow(2))

    def test_bucket_invalid_cost(self):
        bucket = TokenBucket(2, 0, lambda: 0)
        with self.assertRaises(ValueError):
            bucket.allow(0)

    def test_bucket_nan_rejected(self):
        bucket = TokenBucket(2, 0, lambda: 0)
        with self.assertRaises(ValueError):
            bucket.allow(float("nan"))

    def test_split_tie(self):
        self.assertEqual(split_amount(100, [1, 1, 1]), [34, 33, 33])

    def test_split_large(self):
        total = 10**100
        result = split_amount(total, [3, 7])
        self.assertEqual(sum(result), total)
        self.assertEqual(result[0], total * 3 // 10)

    def test_split_zero_weight(self):
        self.assertEqual(split_amount(5, [0, 1]), [0, 5])

    def test_split_invalid_bool(self):
        with self.assertRaises(ValueError):
            split_amount(1, [True, 1])

    def test_wrap_whitespace(self):
        self.assertEqual(wrap_text(" a\tb\nc ", 3), ["a b", "c"])

    def test_wrap_long_word(self):
        self.assertEqual(wrap_text("abcdef x", 3), ["abcdef", "x"])

    def test_wrap_empty(self):
        self.assertEqual(wrap_text(" \t ", 2), [])

    def test_wrap_invalid_width(self):
        with self.assertRaises(ValueError):
            wrap_text("x", 0)
