import os
import subprocess
import sys
import unittest

import corelib


ROOT = os.path.dirname(os.path.abspath(__file__))


def run_python(code, timeout=10):
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


class TopoSortTests(unittest.TestCase):
    def test_example_order(self):
        self.assertEqual(
            corelib.topo_sort({"b": ["a"], "c": [], "a": []}),
            ["a", "b", "c"],
        )

    def test_smallest_ready_node_comes_first(self):
        self.assertEqual(
            corelib.topo_sort({"d": [], "c": ["d"], "b": ["d"], "a": []}),
            ["a", "d", "b", "c"],
        )

    def test_dependency_only_nodes_are_included(self):
        result = run_python(
            "import corelib\n"
            "print(corelib.topo_sort({'b': ['a']}))\n"
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "['a', 'b']")

    def test_duplicate_dependencies_count_once(self):
        self.assertEqual(
            corelib.topo_sort({"a": ["b", "b", "c"], "b": [], "c": []}),
            ["b", "c", "a"],
        )

    def test_accepts_tuples_and_sets(self):
        self.assertEqual(
            corelib.topo_sort({"c": {"a"}, "b": ("a",), "a": []}),
            ["a", "b", "c"],
        )

    def test_does_not_modify_input(self):
        deps = {"b": ["a"], "a": []}
        original = {"b": ["a"], "a": []}
        corelib.topo_sort(deps)
        self.assertEqual(deps, original)

    def test_empty_mapping(self):
        self.assertEqual(corelib.topo_sort({}), [])

    def test_cycle_raises_cycle_error(self):
        result = run_python(
            "import corelib\n"
            "try:\n"
            "    corelib.topo_sort({'a': ['b'], 'b': ['a']})\n"
            "except corelib.CycleError:\n"
            "    print('cycle')\n"
            "else:\n"
            "    print('no')\n"
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "cycle")

    def test_self_dependency_is_a_cycle(self):
        result = run_python(
            "import corelib\n"
            "try:\n"
            "    corelib.topo_sort({'a': ['a']})\n"
            "except corelib.CycleError:\n"
            "    print('cycle')\n"
            "else:\n"
            "    print('no')\n"
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "cycle")


class ParseCsvLineTests(unittest.TestCase):
    def test_empty_line(self):
        self.assertEqual(corelib.parse_csv_line(""), [""])

    def test_trailing_comma(self):
        self.assertEqual(corelib.parse_csv_line("a,"), ["a", ""])

    def test_only_commas(self):
        self.assertEqual(corelib.parse_csv_line(",,"), ["", "", ""])

    def test_unquoted_fields_keep_spaces(self):
        self.assertEqual(corelib.parse_csv_line(" a , b "), [" a ", " b "])

    def test_quoted_field_with_comma(self):
        self.assertEqual(corelib.parse_csv_line('"a,b",c'), ["a,b", "c"])

    def test_doubled_quotes_become_one_quote(self):
        self.assertEqual(corelib.parse_csv_line('"a""b"'), ['a"b'])

    def test_empty_quoted_field(self):
        self.assertEqual(corelib.parse_csv_line('""'), [""])

    def test_quoted_field_keeps_spaces(self):
        self.assertEqual(corelib.parse_csv_line('" a "'), [" a "])

    def test_multiple_quoted_fields(self):
        self.assertEqual(
            corelib.parse_csv_line('"a,b","x""y",z'),
            ["a,b", 'x"y', "z"],
        )

    def test_unterminated_quote(self):
        with self.assertRaises(ValueError):
            corelib.parse_csv_line('"a')

    def test_text_after_closing_quote(self):
        with self.assertRaises(ValueError):
            corelib.parse_csv_line('"a"b')

    def test_space_after_closing_quote(self):
        with self.assertRaises(ValueError):
            corelib.parse_csv_line('"a" ,b')

    def test_quote_inside_unquoted_field(self):
        with self.assertRaises(ValueError):
            corelib.parse_csv_line('a"b')

    def test_quoted_field_can_be_followed_by_comma(self):
        self.assertEqual(corelib.parse_csv_line('"a",b'), ["a", "b"])

    def test_quoted_field_at_end(self):
        self.assertEqual(corelib.parse_csv_line('a,"b"'), ["a", "b"])


class CompareVersionsTests(unittest.TestCase):
    def test_numeric_parts_compare_numerically(self):
        self.assertEqual(corelib.compare_versions("1.10.0", "1.9.0"), 1)
        self.assertEqual(corelib.compare_versions("1.9.0", "1.10.0"), -1)

    def test_equal_versions(self):
        self.assertEqual(corelib.compare_versions("2.3.4", "2.3.4"), 0)

    def test_major_minor_patch_order(self):
        self.assertEqual(corelib.compare_versions("1.2.3", "1.2.4"), -1)
        self.assertEqual(corelib.compare_versions("1.3.0", "1.2.9"), 1)

    def test_prerelease_is_lower(self):
        self.assertEqual(corelib.compare_versions("1.0.0-alpha", "1.0.0"), -1)
        self.assertEqual(corelib.compare_versions("1.0.0", "1.0.0-rc.1"), 1)

    def test_numeric_prerelease_identifiers(self):
        self.assertEqual(corelib.compare_versions("1.0.0-2", "1.0.0-10"), -1)
        self.assertEqual(corelib.compare_versions("1.0.0-10", "1.0.0-2"), 1)

    def test_numeric_identifier_is_lower_than_text(self):
        self.assertEqual(corelib.compare_versions("1.0.0-9", "1.0.0-alpha"), -1)
        self.assertEqual(corelib.compare_versions("1.0.0-alpha", "1.0.0-9"), 1)

    def test_fewer_prerelease_identifiers_is_lower(self):
        self.assertEqual(
            corelib.compare_versions("1.0.0-alpha", "1.0.0-alpha.1"), -1
        )
        self.assertEqual(
            corelib.compare_versions("1.0.0-alpha.1", "1.0.0-alpha"), 1
        )

    def test_ascii_order_for_text_identifiers(self):
        self.assertEqual(corelib.compare_versions("1.0.0-A", "1.0.0-a"), -1)
        self.assertEqual(corelib.compare_versions("1.0.0-rc.2", "1.0.0-rc.10"), -1)

    def test_leading_zero_in_core_is_invalid(self):
        for version in ("01.0.0", "1.01.0", "1.0.01"):
            with self.assertRaises(ValueError):
                corelib.compare_versions(version, "1.0.0")

    def test_leading_zero_in_numeric_prerelease_is_invalid(self):
        with self.assertRaises(ValueError):
            corelib.compare_versions("1.0.0-01", "1.0.0-1")

    def test_invalid_formats(self):
        invalid = ["", "1", "1.2", "1.2.3.4", "1..2", "a.b.c", "1.2.3-", "1.2.3-a..b"]
        for version in invalid:
            with self.assertRaises(ValueError):
                corelib.compare_versions(version, "1.0.0")

    def test_invalid_prerelease_characters(self):
        for version in ("1.0.0-rc_1", "1.0.0-rc 1", "1.0.0-rc+1"):
            with self.assertRaises(ValueError):
                corelib.compare_versions(version, "1.0.0")


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class TokenBucketTests(unittest.TestCase):
    def test_starts_full(self):
        bucket = corelib.TokenBucket(5, 1, FakeClock())
        self.assertTrue(bucket.allow(5))
        self.assertFalse(bucket.allow(1))

    def test_fractional_refill_works(self):
        clock = FakeClock()
        bucket = corelib.TokenBucket(10, 2, clock)
        self.assertTrue(bucket.allow(10))
        clock.now = 0.5
        self.assertTrue(bucket.allow(1))

    def test_refill_is_capped_at_capacity(self):
        clock = FakeClock()
        bucket = corelib.TokenBucket(5, 1, clock)
        self.assertTrue(bucket.allow(5))
        clock.now = 100
        self.assertTrue(bucket.allow(3))
        self.assertFalse(bucket.allow(3))
        self.assertTrue(bucket.allow(2))

    def test_failed_allow_removes_nothing(self):
        bucket = corelib.TokenBucket(5, 0, FakeClock())
        self.assertTrue(bucket.allow(4))
        self.assertFalse(bucket.allow(2))
        self.assertTrue(bucket.allow(1))

    def test_cost_above_capacity_always_fails(self):
        bucket = corelib.TokenBucket(5, 0, FakeClock())
        self.assertFalse(bucket.allow(6))
        self.assertTrue(bucket.allow(5))

    def test_cost_exactly_capacity_succeeds(self):
        bucket = corelib.TokenBucket(5, 0, FakeClock())
        self.assertTrue(bucket.allow(5))

    def test_partial_refill(self):
        clock = FakeClock()
        bucket = corelib.TokenBucket(1, 4, clock)
        self.assertTrue(bucket.allow(1))
        clock.now = 0.25
        self.assertTrue(bucket.allow(1))

    def test_invalid_constructor_values(self):
        clock = FakeClock()
        for capacity, rate in ((0, 1), (-1, 1), (1, -1)):
            with self.assertRaises(ValueError):
                corelib.TokenBucket(capacity, rate, clock)

    def test_invalid_costs(self):
        bucket = corelib.TokenBucket(5, 1, FakeClock())
        for cost in (0, -1):
            with self.assertRaises(ValueError):
                bucket.allow(cost)

    def test_not_a_number_values_are_rejected(self):
        clock = FakeClock()
        nan = float("nan")
        with self.assertRaises(ValueError):
            corelib.TokenBucket(nan, 1, clock)
        with self.assertRaises(ValueError):
            corelib.TokenBucket(5, nan, clock)
        bucket = corelib.TokenBucket(5, 1, clock)
        with self.assertRaises(ValueError):
            bucket.allow(nan)


class SplitAmountTests(unittest.TestCase):
    def test_example(self):
        self.assertEqual(corelib.split_amount(100, [1, 1, 1]), [34, 33, 33])

    def test_remainders_go_to_largest_first(self):
        self.assertEqual(corelib.split_amount(10, [1, 1, 1, 1]), [3, 3, 2, 2])

    def test_ties_go_to_earlier_entries(self):
        self.assertEqual(corelib.split_amount(5, [1, 1]), [3, 2])

    def test_zero_weights_get_nothing(self):
        self.assertEqual(corelib.split_amount(11, [0, 2, 0]), [0, 11, 0])

    def test_zero_total(self):
        self.assertEqual(corelib.split_amount(0, [1, 2, 3]), [0, 0, 0])

    def test_sum_is_exact_and_large(self):
        total = 10 ** 20 + 7
        weights = [3, 5, 11, 13]
        result = corelib.split_amount(total, weights)
        self.assertEqual(sum(result), total)
        self.assertTrue(all(isinstance(part, int) for part in result))

    def test_large_integers_use_largest_remainder(self):
        total = 100000000000000000000
        result = corelib.split_amount(total, [1, 1, 1])
        self.assertEqual(sum(result), total)
        self.assertEqual(result[0] - result[1], 1)

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            corelib.split_amount(-1, [1])
        with self.assertRaises(ValueError):
            corelib.split_amount(10, [])
        with self.assertRaises(ValueError):
            corelib.split_amount(10, [0, 0])
        with self.assertRaises(ValueError):
            corelib.split_amount(10, [1, -1])
        with self.assertRaises(ValueError):
            corelib.split_amount(10, [1, 1.5])
        with self.assertRaises(ValueError):
            corelib.split_amount(10.0, [1])


class WrapTextTests(unittest.TestCase):
    def test_basic_wrap(self):
        self.assertEqual(
            corelib.wrap_text("the quick brown fox", 10),
            ["the quick", "brown fox"],
        )

    def test_any_whitespace_separates_words(self):
        self.assertEqual(
            corelib.wrap_text("a\tb\nc  d", 3),
            ["a b", "c d"],
        )

    def test_long_word_is_not_broken(self):
        self.assertEqual(
            corelib.wrap_text("a abcdefgh b", 3),
            ["a", "abcdefgh", "b"],
        )

    def test_word_longer_than_width_alone(self):
        self.assertEqual(corelib.wrap_text("abcdefgh", 2), ["abcdefgh"])

    def test_empty_and_whitespace_only(self):
        self.assertEqual(corelib.wrap_text("", 5), [])
        self.assertEqual(corelib.wrap_text(" \t\n ", 5), [])

    def test_width_below_one(self):
        for width in (0, -1):
            with self.assertRaises(ValueError):
                corelib.wrap_text("a b", width)

    def test_exact_fit_uses_one_space(self):
        self.assertEqual(corelib.wrap_text("ab cd", 5), ["ab cd"])
        self.assertEqual(corelib.wrap_text("ab cd", 4), ["ab", "cd"])

    def test_no_line_has_edge_whitespace(self):
        lines = corelib.wrap_text("  one   two   three  ", 7)
        self.assertEqual(lines, ["one two", "three"])
        for line in lines:
            self.assertEqual(line, line.strip())


if __name__ == "__main__":
    unittest.main()
