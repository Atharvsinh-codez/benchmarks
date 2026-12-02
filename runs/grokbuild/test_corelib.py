"""Tests for corelib. Each bug fixed in the starter has a case that the starter fails."""

import threading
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


def _within(fn, seconds=1.0):
    """Run fn and fail instead of hanging if a broken implementation loops."""
    err = []
    out = []

    def run():
        try:
            out.append(fn())
        except BaseException as exc:  # noqa: BLE001 - re-raised below
            err.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        raise AssertionError("timed out")
    if err:
        raise err[0]
    return out[0]


class TestTopoSort(unittest.TestCase):
    def test_example_order(self):
        self.assertEqual(topo_sort({"b": ["a"], "c": [], "a": []}), ["a", "b", "c"])

    def test_smallest_ready_node_not_insertion_order(self):
        self.assertEqual(topo_sort({"c": ["b"], "b": [], "a": []}), ["a", "b", "c"])

    def test_dependency_only_node_is_included(self):
        self.assertEqual(_within(lambda: topo_sort({"a": ["b"]})), ["b", "a"])

    def test_duplicate_dependencies_count_once(self):
        self.assertEqual(topo_sort({"b": ["a", "a"], "a": []}), ["a", "b"])

    def test_empty_dict(self):
        self.assertEqual(topo_sort({}), [])

    def test_self_cycle(self):
        with self.assertRaises(CycleError):
            _within(lambda: topo_sort({"a": ["a"]}))

    def test_two_node_cycle(self):
        with self.assertRaises(CycleError):
            _within(lambda: topo_sort({"a": ["b"], "b": ["a"]}))

    def test_does_not_modify_input(self):
        inner = ["a"]
        deps = {"b": inner, "c": [], "a": []}
        topo_sort(deps)
        self.assertEqual(inner, ["a"])
        self.assertEqual(set(deps), {"a", "b", "c"})

    def test_numeric_nodes(self):
        self.assertEqual(topo_sort({2: [1], 1: []}), [1, 2])

    def test_cycle_error_is_value_error(self):
        self.assertTrue(issubclass(CycleError, ValueError))


class TestParseCsvLine(unittest.TestCase):
    def test_empty_line(self):
        self.assertEqual(parse_csv_line(""), [""])

    def test_trailing_comma(self):
        self.assertEqual(parse_csv_line("a,"), ["a", ""])

    def test_plain_fields_keep_spaces(self):
        self.assertEqual(parse_csv_line(" a , b "), [" a ", " b "])

    def test_quoted_comma(self):
        self.assertEqual(parse_csv_line('a,"b,c",d'), ["a", "b,c", "d"])

    def test_escaped_quote(self):
        self.assertEqual(parse_csv_line('"a""b"'), ['a"b'])

    def test_empty_quoted_field(self):
        self.assertEqual(parse_csv_line('""'), [""])

    def test_unterminated_quote(self):
        with self.assertRaises(ValueError):
            parse_csv_line('"abc')

    def test_text_after_closing_quote(self):
        with self.assertRaises(ValueError):
            parse_csv_line('"ab"c')

    def test_quote_inside_unquoted_field(self):
        with self.assertRaises(ValueError):
            parse_csv_line('a"b')

    def test_only_comma(self):
        self.assertEqual(parse_csv_line(","), ["", ""])


class TestCompareVersions(unittest.TestCase):
    def test_numeric_not_lexical(self):
        self.assertEqual(compare_versions("1.10.0", "1.9.0"), 1)
        self.assertEqual(compare_versions("1.9.0", "1.10.0"), -1)

    def test_equal(self):
        self.assertEqual(compare_versions("1.4.0", "1.4.0"), 0)

    def test_prerelease_lower_than_release(self):
        self.assertEqual(compare_versions("1.0.0-alpha", "1.0.0"), -1)
        self.assertEqual(compare_versions("1.0.0", "1.0.0-rc.1"), 1)

    def test_prerelease_identifiers(self):
        self.assertEqual(compare_versions("1.0.0-alpha", "1.0.0-alpha.1"), -1)
        self.assertEqual(compare_versions("1.0.0-alpha.1", "1.0.0-alpha.beta"), -1)
        self.assertEqual(compare_versions("1.0.0-beta", "1.0.0-rc.1"), -1)

    def test_numeric_identifiers(self):
        self.assertEqual(compare_versions("1.0.0-2", "1.0.0-10"), -1)
        self.assertEqual(compare_versions("1.0.0-10", "1.0.0-2a"), -1)

    def test_core_before_prerelease(self):
        self.assertEqual(compare_versions("1.0.0-rc.1", "1.0.1-alpha"), -1)

    def test_leading_zero_rejected(self):
        for bad in ("01.0.0", "1.02.0", "1.0.03", "1.0.0-01", "1.0.0-rc.01"):
            with self.assertRaises(ValueError):
                compare_versions(bad, "1.0.0")

    def test_zero_component_allowed(self):
        self.assertEqual(compare_versions("0.0.0", "0.0.1"), -1)
        self.assertEqual(compare_versions("1.0.0-0", "1.0.0-1"), -1)

    def test_malformed(self):
        for bad in ("1.0", "1.0.0.1", "1.0.0-", "1.0.0-a..b", "", "1.0.0-a_b", "1.2.3+build"):
            with self.assertRaises(ValueError):
                compare_versions(bad, "1.2.3")

    def test_ascii_case(self):
        self.assertEqual(compare_versions("1.0.0-A", "1.0.0-a"), -1)

    def test_hyphen_in_identifier(self):
        # The hyphen splits the prerelease off the core only. Inside the
        # prerelease, '-' is an identifier character, not a separator.
        self.assertEqual(compare_versions("1.0.0-rc-1", "1.0.0-rc-2"), -1)
        self.assertEqual(compare_versions("1.0.0-rc-1", "1.0.0-rc.1"), 1)


class TestTokenBucket(unittest.TestCase):
    def test_fractional_refill(self):
        now = [0.0]
        bucket = TokenBucket(1, 1, lambda: now[0])
        self.assertTrue(bucket.allow(1))
        now[0] = 0.5
        self.assertTrue(bucket.allow(0.5))

    def test_failed_allow_removes_nothing(self):
        bucket = TokenBucket(5, 0, lambda: 0.0)
        self.assertFalse(bucket.allow(6))
        self.assertTrue(bucket.allow(5))

    def test_does_not_exceed_capacity(self):
        now = [0.0]
        bucket = TokenBucket(2, 100, lambda: now[0])
        self.assertTrue(bucket.allow(2))
        now[0] = 10.0
        self.assertTrue(bucket.allow(2))
        self.assertFalse(bucket.allow(0.1))

    def test_invalid_constructor(self):
        with self.assertRaises(ValueError):
            TokenBucket(0, 1, lambda: 0.0)
        with self.assertRaises(ValueError):
            TokenBucket(-1, 1, lambda: 0.0)
        with self.assertRaises(ValueError):
            TokenBucket(1, -0.1, lambda: 0.0)

    def test_invalid_cost(self):
        bucket = TokenBucket(1, 0, lambda: 0.0)
        with self.assertRaises(ValueError):
            bucket.allow(0)
        with self.assertRaises(ValueError):
            bucket.allow(-1)

    def test_zero_rate_stays_full_until_spent(self):
        bucket = TokenBucket(3, 0, lambda: 0.0)
        self.assertTrue(bucket.allow(1))
        self.assertTrue(bucket.allow(2))
        self.assertFalse(bucket.allow(1))

    def test_bool_rejected(self):
        with self.assertRaises(ValueError):
            TokenBucket(True, 1, lambda: 0.0)
        bucket = TokenBucket(1, 0, lambda: 0.0)
        with self.assertRaises(ValueError):
            bucket.allow(True)


class TestSplitAmount(unittest.TestCase):
    def test_equal_weights_example(self):
        self.assertEqual(split_amount(100, [1, 1, 1]), [34, 33, 33])

    def test_tie_goes_to_earlier_entry(self):
        self.assertEqual(split_amount(1, [1, 1]), [1, 0])

    def test_zero_weight(self):
        self.assertEqual(split_amount(5, [0, 1]), [0, 5])

    def test_large_integer_exact(self):
        total = 10**50
        parts = split_amount(total, [1, 2, 3])
        self.assertEqual(sum(parts), total)
        self.assertEqual(len(parts), 3)

    def test_single_weight(self):
        self.assertEqual(split_amount(50, [4]), [50])

    def test_proportional(self):
        self.assertEqual(split_amount(10, [1, 1, 1]), [4, 3, 3])

    def test_validation(self):
        with self.assertRaises(ValueError):
            split_amount(-1, [1])
        with self.assertRaises(ValueError):
            split_amount(1, [])
        with self.assertRaises(ValueError):
            split_amount(1, [0, 0])
        with self.assertRaises(ValueError):
            split_amount(1, [1, -1])
        with self.assertRaises(ValueError):
            split_amount(1, (1, 1))
        with self.assertRaises(ValueError):
            split_amount(True, [1])


class TestWrapText(unittest.TestCase):
    def test_greedy_space(self):
        self.assertEqual(wrap_text("aaa bb cccc", 6), ["aaa bb", "cccc"])

    def test_any_whitespace(self):
        self.assertEqual(wrap_text("hello  world\tok", 80), ["hello world ok"])
        self.assertEqual(wrap_text("a\nb", 5), ["a b"])

    def test_no_words(self):
        self.assertEqual(wrap_text("   \t\n", 5), [])
        self.assertEqual(wrap_text("", 4), [])

    def test_long_word_unbroken(self):
        self.assertEqual(wrap_text("supercalifragilistic", 5), ["supercalifragilistic"])
        self.assertEqual(
            wrap_text("hi supercalifragilistic there", 10),
            ["hi", "supercalifragilistic", "there"],
        )

    def test_width_below_one(self):
        with self.assertRaises(ValueError):
            wrap_text("a", 0)
        with self.assertRaises(ValueError):
            wrap_text("a", -3)

    def test_exact_fit(self):
        self.assertEqual(wrap_text("hello world", 11), ["hello world"])
        self.assertEqual(wrap_text("hello world", 10), ["hello", "world"])

    def test_no_edge_whitespace(self):
        self.assertEqual(wrap_text("  a   b  ", 5), ["a b"])


if __name__ == "__main__":
    unittest.main()
