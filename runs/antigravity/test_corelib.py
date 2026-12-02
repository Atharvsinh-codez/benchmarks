"""Unit tests for corelib.py."""

import copy
import unittest

import corelib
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
    def test_empty_dict(self):
        self.assertEqual(topo_sort({}), [])

    def test_example_lexicographic_step_by_step(self):
        # Must output 'b' before 'c' because 'b' becomes ready right after 'a'
        deps = {"b": ["a"], "c": [], "a": []}
        self.assertEqual(topo_sort(deps), ["a", "b", "c"])

    def test_implicit_dependency_only_node(self):
        deps = {"b": ["a"], "c": ["b"]}
        self.assertEqual(topo_sort(deps), ["a", "b", "c"])

    def test_duplicate_dependencies_count_once(self):
        deps = {"c": ["a", "a", "b", "b"], "b": ("a", "a"), "a": set()}
        self.assertEqual(topo_sort(deps), ["a", "b", "c"])

    def test_tuple_and_set_collections(self):
        deps = {"d": ("b", "c"), "b": {"a"}, "c": ("a",)}
        self.assertEqual(topo_sort(deps), ["a", "b", "c", "d"])

    def test_does_not_mutate_input_or_inner_collections(self):
        inner_b = ["a"]
        inner_c = {"b"}
        deps = {"b": inner_b, "c": inner_c, "a": ()}
        snapshot = copy.deepcopy(deps)
        result = topo_sort(deps)
        self.assertEqual(result, ["a", "b", "c"])
        self.assertEqual(deps, snapshot)
        self.assertIs(deps["b"], inner_b)
        self.assertIs(deps["c"], inner_c)

    def test_self_cycle_raises_cycle_error(self):
        with self.assertRaises(CycleError):
            topo_sort({"a": ["a"]})

    def test_two_node_cycle_raises_cycle_error(self):
        with self.assertRaises(CycleError):
            topo_sort({"a": ["b"], "b": ["a"]})

    def test_partial_cycle_with_valid_nodes_raises(self):
        with self.assertRaises(CycleError):
            topo_sort({"ok": [], "x": ["y"], "y": ["z"], "z": ["x"]})

    def test_cycle_error_is_value_error(self):
        self.assertTrue(issubclass(CycleError, ValueError))

    def test_integer_nodes_smallest_first(self):
        deps = {3: [1], 2: [], 4: [2], 1: []}
        self.assertEqual(topo_sort(deps), [1, 2, 3, 4])


class TestParseCsvLine(unittest.TestCase):
    def test_empty_line_returns_single_empty_field(self):
        self.assertEqual(parse_csv_line(""), [""])

    def test_trailing_comma_produces_empty_field(self):
        self.assertEqual(parse_csv_line("a,"), ["a", ""])
        self.assertEqual(parse_csv_line(","), ["", ""])
        self.assertEqual(parse_csv_line(",,"), ["", "", ""])

    def test_preserves_spaces_in_unquoted_fields(self):
        self.assertEqual(parse_csv_line(" a , b ,  "), [" a ", " b ", "  "])

    def test_quoted_fields_with_commas(self):
        self.assertEqual(parse_csv_line('"a,b",c,"d,e,f"'), ["a,b", "c", "d,e,f"])

    def test_escaped_double_quotes_inside_quoted_field(self):
        self.assertEqual(parse_csv_line('"say ""hi""",x'), ['say "hi"', "x"])
        self.assertEqual(parse_csv_line('""""'), ['"'])
        self.assertEqual(parse_csv_line('""'), [""])
        self.assertEqual(parse_csv_line('a,"",b'), ["a", "", "b"])
        self.assertEqual(parse_csv_line('a,""'), ["a", ""])

    def test_unterminated_quoted_field_raises(self):
        for bad in ('"abc', 'a,"b', '"a""', '"""'):
            with self.subTest(line=bad):
                with self.assertRaises(ValueError):
                    parse_csv_line(bad)

    def test_text_after_closing_quote_raises(self):
        for bad in ('"abc"def', '"a" ,b', 'x,"y"z'):
            with self.subTest(line=bad):
                with self.assertRaises(ValueError):
                    parse_csv_line(bad)

    def test_quote_inside_unquoted_field_raises(self):
        for bad in ('a"b', ' "a"', 'x,y"z'):
            with self.subTest(line=bad):
                with self.assertRaises(ValueError):
                    parse_csv_line(bad)


class TestCompareVersions(unittest.TestCase):
    def test_numeric_core_comparison(self):
        self.assertEqual(compare_versions("1.10.0", "1.2.0"), 1)
        self.assertEqual(compare_versions("1.2.0", "1.10.0"), -1)
        self.assertEqual(compare_versions("2.0.0", "10.0.0"), -1)
        self.assertEqual(compare_versions("1.2.10", "1.2.2"), 1)
        self.assertEqual(compare_versions("0.0.0", "0.0.0"), 0)

    def test_prerelease_lower_than_release(self):
        self.assertEqual(compare_versions("1.0.0-alpha", "1.0.0"), -1)
        self.assertEqual(compare_versions("1.0.0", "1.0.0-alpha"), 1)
        self.assertEqual(compare_versions("1.0.0-0", "1.0.0"), -1)

    def test_prerelease_identifier_rules(self):
        # Numeric compared numerically
        self.assertEqual(compare_versions("1.0.0-rc.2", "1.0.0-rc.10"), -1)
        self.assertEqual(compare_versions("1.0.0-rc.10", "1.0.0-rc.2"), 1)
        # Numeric lower than non-numeric (even when ASCII '-' < '0')
        self.assertEqual(compare_versions("1.0.0-1", "1.0.0-alpha"), -1)
        self.assertEqual(compare_versions("1.0.0-999", "1.0.0--"), -1)
        self.assertEqual(compare_versions("1.0.0-a", "1.0.0-1"), 1)
        # Fewer identifiers is lower when prefix matches
        self.assertEqual(compare_versions("1.0.0-alpha", "1.0.0-alpha.1"), -1)
        self.assertEqual(compare_versions("1.0.0-alpha.1", "1.0.0-alpha"), 1)
        # ASCII order for non-numeric identifiers
        self.assertEqual(compare_versions("1.0.0-Alpha", "1.0.0-alpha"), -1)
        # Hyphens inside prerelease are allowed
        self.assertEqual(compare_versions("1.0.0-alpha-1", "1.0.0-alpha-2"), -1)
        self.assertEqual(compare_versions("1.0.0-01a", "1.0.0-01a"), 0)

    def test_invalid_formats_raise_value_error(self):
        invalid = [
            "",
            "1.0",
            "1.0.0.0",
            "01.0.0",
            "1.02.0",
            "1.0.00",
            "1.0.0-",
            "1.0.0-.",
            "1.0.0-alpha..1",
            "1.0.0-alpha.",
            "1.0.0-.alpha",
            "1.0.0-01",
            "1.0.0-rc.00",
            "1.0.0-alpha_1",
            "1.0.0+build",
            " 1.0.0",
            "1.0.0 ",
            "v1.0.0",
            "-1.0.0",
            "+1.0.0",
            "1.a.0",
        ]
        for bad in invalid:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    compare_versions(bad, "1.0.0")
                with self.assertRaises(ValueError):
                    compare_versions("1.0.0", bad)


class TestTokenBucket(unittest.TestCase):
    def test_starts_full_and_does_not_deduct_on_deny(self):
        t = [0.0]
        bucket = TokenBucket(5, 1, lambda: t[0])
        self.assertTrue(bucket.allow(3))
        self.assertFalse(bucket.allow(3))  # only 2 left; must NOT remove 3!
        self.assertTrue(bucket.allow(2))   # the 2 tokens must still be there
        self.assertFalse(bucket.allow(1))

    def test_fractional_second_refill(self):
        t = [0.0]
        bucket = TokenBucket(10, 2, lambda: t[0])
        self.assertTrue(bucket.allow(10))
        t[0] = 0.5
        self.assertTrue(bucket.allow(1))   # 0.5s * 2/s = 1.0 token
        self.assertFalse(bucket.allow(0.5))
        t[0] = 0.75
        self.assertTrue(bucket.allow(0.5))  # 0.25s * 2/s = 0.5 token

    def test_capped_at_capacity(self):
        t = [0.0]
        bucket = TokenBucket(5, 10, lambda: t[0])
        t[0] = 100.0
        self.assertFalse(bucket.allow(6))
        self.assertTrue(bucket.allow(5))
        self.assertFalse(bucket.allow(1))

    def test_zero_refill_rate_allowed(self):
        t = [0.0]
        bucket = TokenBucket(3, 0, lambda: t[0])
        self.assertTrue(bucket.allow(3))
        t[0] = 1000.0
        self.assertFalse(bucket.allow(1))

    def test_cost_above_capacity_always_false_and_preserves_tokens(self):
        t = [0.0]
        bucket = TokenBucket(5, 1, lambda: t[0])
        self.assertFalse(bucket.allow(6))
        self.assertTrue(bucket.allow(5))

    def test_invalid_arguments_raise_value_error(self):
        clock = lambda: 0.0
        for bad_cap in (0, -1, -0.1, True, float("nan")):
            with self.assertRaises(ValueError):
                TokenBucket(bad_cap, 1, clock)
        for bad_rate in (-1, -0.01, False, float("nan")):
            with self.assertRaises(ValueError):
                TokenBucket(5, bad_rate, clock)
        bucket = TokenBucket(5, 1, clock)
        for bad_cost in (0, -2, -0.5, False, float("nan")):
            with self.assertRaises(ValueError):
                bucket.allow(bad_cost)


class TestSplitAmount(unittest.TestCase):
    def test_docstring_example(self):
        self.assertEqual(split_amount(100, [1, 1, 1]), [34, 33, 33])

    def test_largest_remainder_ordering_and_ties(self):
        # 10 / 6 = 1 + 4/6, 20 / 6 = 3 + 2/6, 30 / 6 = 5 + 0/6 -> exact
        self.assertEqual(split_amount(10, [1, 2, 3]), [2, 3, 5])
        # Remainders for total=5, weights=[1, 2, 1]: 1.25, 2.5, 1.25 -> middle gets leftover
        self.assertEqual(split_amount(5, [1, 2, 1]), [1, 3, 1])
        # Tie goes to earlier entry
        self.assertEqual(split_amount(1, [1, 1]), [1, 0])
        self.assertEqual(split_amount(5, [1, 1]), [3, 2])
        self.assertEqual(split_amount(2, [1, 1, 1]), [1, 1, 0])

    def test_zero_total_and_zero_weights(self):
        self.assertEqual(split_amount(0, [1, 2, 3]), [0, 0, 0])
        self.assertEqual(split_amount(100, [0, 1, 0]), [0, 100, 0])
        self.assertEqual(split_amount(1, [0, 1, 1]), [0, 1, 0])

    def test_exact_for_arbitrarily_large_integers(self):
        big = 10**40 + 2
        res = split_amount(big, [10**30, 10**30, 10**30])
        self.assertEqual(sum(res), big)
        base = 10**40 // 3
        # 10**40 = 3 * base + 1, so big = 3 * base + 3 = 3 * (base + 1)
        self.assertEqual(res, [base + 1, base + 1, base + 1])

        big2 = 10**50 + 1
        res2 = split_amount(big2, [1, 1, 1])
        self.assertEqual(sum(res2), big2)
        q = big2 // 3
        self.assertEqual(res2, [q + 1, q + 1, q])

    def test_invalid_inputs_raise_value_error(self):
        with self.assertRaises(ValueError):
            split_amount(-1, [1, 1])
        with self.assertRaises(ValueError):
            split_amount(10.0, [1, 1])
        with self.assertRaises(ValueError):
            split_amount(True, [1, 1])
        with self.assertRaises(ValueError):
            split_amount(10, [])
        with self.assertRaises(ValueError):
            split_amount(10, [0, 0])
        with self.assertRaises(ValueError):
            split_amount(10, [1, -1])
        with self.assertRaises(ValueError):
            split_amount(10, [1.5, 2.5])
        with self.assertRaises(ValueError):
            split_amount(10, [True, 1])


class TestWrapText(unittest.TestCase):
    def test_empty_and_whitespace_only_return_empty_list(self):
        self.assertEqual(wrap_text("", 10), [])
        self.assertEqual(wrap_text("   \t\n\r  ", 10), [])

    def test_basic_greedy_wrapping_counts_separating_space(self):
        # "ab cd" has length 5, so width=4 must wrap
        self.assertEqual(wrap_text("ab cd ef", 4), ["ab", "cd", "ef"])
        self.assertEqual(wrap_text("ab cd ef", 5), ["ab cd", "ef"])

    def test_no_leading_or_trailing_whitespace_and_all_whitespace_collapsed(self):
        self.assertEqual(wrap_text("  hello\t\tworld\n\nfoo   bar  ", 11), ["hello world", "foo bar"])

    def test_long_word_alone_unbroken_without_leading_empty_line(self):
        self.assertEqual(wrap_text("superlongword", 5), ["superlongword"])
        self.assertEqual(wrap_text("hi superlongword ok", 5), ["hi", "superlongword", "ok"])
        self.assertEqual(wrap_text("a b", 1), ["a", "b"])

    def test_invalid_width_raises_value_error(self):
        for bad in (0, -1, -10, False):
            with self.assertRaises(ValueError):
                wrap_text("hello", bad)
        with self.assertRaises(ValueError):
            wrap_text("", 0)


if __name__ == "__main__":
    unittest.main()
