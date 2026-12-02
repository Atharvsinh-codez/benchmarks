"""Tests for corelib. Each case checks a sentence of the docstring."""

import unittest

from corelib import (
    CycleError,
    TokenBucket,
    compare_versions,
    parse_csv_line,
    split_amount,
    topo_sort,
    wrap_text,
)


class TestTopoSort(unittest.TestCase):
    def test_example_order(self):
        self.assertEqual(topo_sort({"b": ["a"], "c": [], "a": []}), ["a", "b", "c"])

    def test_dependency_only_node_is_included(self):
        self.assertEqual(topo_sort({"b": ["a"]}), ["a", "b"])

    def test_duplicate_dependencies_count_once(self):
        self.assertEqual(topo_sort({"b": ["a", "a"], "a": []}), ["a", "b"])

    def test_smallest_ready_node_wins(self):
        deps = {"c": ["a"], "b": ["a"], "a": []}
        self.assertEqual(topo_sort(deps), ["a", "b", "c"])

    def test_empty_dict(self):
        self.assertEqual(topo_sort({}), [])

    def test_self_cycle(self):
        with self.assertRaises(CycleError):
            topo_sort({"a": ["a"]})

    def test_two_node_cycle(self):
        with self.assertRaises(CycleError):
            topo_sort({"a": ["b"], "b": ["a"]})

    def test_cycle_error_is_value_error(self):
        self.assertTrue(issubclass(CycleError, ValueError))

    def test_input_is_not_modified(self):
        deps = {"b": ["a", "a"], "a": []}
        snapshot = {key: list(value) for key, value in deps.items()}
        topo_sort(deps)
        self.assertEqual(deps, {"b": ["a", "a"], "a": []})
        self.assertEqual(deps["b"], snapshot["b"])

    def test_set_and_tuple_dependencies(self):
        self.assertEqual(topo_sort({"b": {"a"}, "a": ()}), ["a", "b"])


class TestParseCsvLine(unittest.TestCase):
    def test_empty_line(self):
        self.assertEqual(parse_csv_line(""), [""])

    def test_trailing_comma(self):
        self.assertEqual(parse_csv_line("a,"), ["a", ""])

    def test_spaces_are_kept(self):
        self.assertEqual(parse_csv_line("a, b"), ["a", " b"])

    def test_quoted_comma(self):
        self.assertEqual(parse_csv_line('a,"b,c",d'), ["a", "b,c", "d"])

    def test_escaped_quote(self):
        self.assertEqual(parse_csv_line('"b""c"'), ['b"c'])

    def test_unterminated_quote(self):
        with self.assertRaises(ValueError):
            parse_csv_line('"abc')

    def test_text_after_closing_quote(self):
        with self.assertRaises(ValueError):
            parse_csv_line('"a"b')

    def test_quote_inside_unquoted_field(self):
        with self.assertRaises(ValueError):
            parse_csv_line('a"b')


class TestCompareVersions(unittest.TestCase):
    def test_numeric_core(self):
        self.assertEqual(compare_versions("1.2.0", "1.10.0"), -1)
        self.assertEqual(compare_versions("1.10.0", "1.2.0"), 1)
        self.assertEqual(compare_versions("1.2.3", "1.2.3"), 0)

    def test_prerelease_is_lower(self):
        self.assertEqual(compare_versions("1.0.0-rc.1", "1.0.0"), -1)
        self.assertEqual(compare_versions("1.0.0", "1.0.0-rc.1"), 1)

    def test_numeric_identifier_lower_than_text(self):
        self.assertEqual(compare_versions("1.0.0-1", "1.0.0-a"), -1)

    def test_fewer_identifiers_is_lower(self):
        self.assertEqual(compare_versions("1.0.0-alpha", "1.0.0-alpha.1"), -1)

    def test_numeric_identifiers_compare_as_integers(self):
        self.assertEqual(compare_versions("1.0.0-2", "1.0.0-10"), -1)

    def test_leading_zero_rejected(self):
        with self.assertRaises(ValueError):
            compare_versions("01.0.0", "1.0.0")
        with self.assertRaises(ValueError):
            compare_versions("1.0.0-01", "1.0.0")

    def test_bad_format_rejected(self):
        for bad in ("1.0", "1.0.0-", "1.0.0.1", "1.0.0-rc..1", ""):
            with self.assertRaises(ValueError):
                compare_versions(bad, "1.0.0")


class TestTokenBucket(unittest.TestCase):
    def test_starts_full_and_refills_fractionally(self):
        clock = {"t": 0.0}

        def now():
            return clock["t"]

        bucket = TokenBucket(10, 2, now)
        self.assertTrue(bucket.allow(10))
        self.assertFalse(bucket.allow(1))
        clock["t"] = 0.5
        self.assertTrue(bucket.allow(1))
        self.assertFalse(bucket.allow(1))

    def test_failed_allow_removes_nothing(self):
        clock = {"t": 0.0}
        bucket = TokenBucket(5, 0, lambda: clock["t"])
        self.assertFalse(bucket.allow(6))
        self.assertTrue(bucket.allow(5))

    def test_cost_above_capacity_is_false(self):
        bucket = TokenBucket(3, 1, lambda: 0.0)
        self.assertFalse(bucket.allow(4))
        self.assertTrue(bucket.allow(3))

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            TokenBucket(0, 1, lambda: 0.0)
        with self.assertRaises(ValueError):
            TokenBucket(True, 1, lambda: 0.0)
        with self.assertRaises(ValueError):
            TokenBucket(1, -1, lambda: 0.0)
        bucket = TokenBucket(1, 1, lambda: 0.0)
        with self.assertRaises(ValueError):
            bucket.allow(0)
        with self.assertRaises(ValueError):
            bucket.allow(False)


class TestSplitAmount(unittest.TestCase):
    def test_example(self):
        self.assertEqual(split_amount(100, [1, 1, 1]), [34, 33, 33])

    def test_tie_goes_to_earlier_entry(self):
        self.assertEqual(split_amount(5, [1, 1]), [3, 2])

    def test_sum_is_exact_for_a_large_total(self):
        shares = split_amount(10**18, [1, 3, 5])
        self.assertEqual(sum(shares), 10**18)
        self.assertEqual(len(shares), 3)

    def test_zero_weight_gets_nothing(self):
        self.assertEqual(split_amount(10, [0, 1]), [0, 10])

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            split_amount(-1, [1])
        with self.assertRaises(ValueError):
            split_amount(True, [1])
        with self.assertRaises(ValueError):
            split_amount(1, [])
        with self.assertRaises(ValueError):
            split_amount(1, [0, 0])
        with self.assertRaises(ValueError):
            split_amount(1, [1, -1])
        with self.assertRaises(ValueError):
            split_amount(1, (1, 1))


class TestWrapText(unittest.TestCase):
    def test_greedy_wrap(self):
        self.assertEqual(wrap_text("hi there", 5), ["hi", "there"])

    def test_word_longer_than_width_stays_unbroken(self):
        self.assertEqual(wrap_text("abcdef", 3), ["abcdef"])

    def test_any_whitespace_separates_words(self):
        self.assertEqual(wrap_text("a\tb\nc", 10), ["a b c"])

    def test_no_words(self):
        self.assertEqual(wrap_text("  \n\t  ", 5), [])

    def test_width_below_one(self):
        with self.assertRaises(ValueError):
            wrap_text("a", 0)

    def test_lines_have_no_edge_whitespace(self):
        lines = wrap_text("  hello   world  ", 20)
        self.assertEqual(lines, ["hello world"])
        self.assertTrue(all(line == line.strip() for line in lines))


if __name__ == "__main__":
    unittest.main()
