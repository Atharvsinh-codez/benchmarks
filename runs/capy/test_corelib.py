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
    def test_example_order_is_smallest_ready_node(self):
        self.assertEqual(topo_sort({"b": ["a"], "c": [], "a": []}), ["a", "b", "c"])

    def test_dependency_only_nodes_are_included(self):
        self.assertEqual(topo_sort({"b": ["a"]}), ["a", "b"])

    def test_picks_one_smallest_node_at_a_time(self):
        self.assertEqual(topo_sort({"c": [], "a": [], "b": ["c"]}), ["a", "c", "b"])

    def test_duplicate_dependencies_count_once(self):
        self.assertEqual(topo_sort({"b": ["a", "a"], "a": []}), ["a", "b"])

    def test_empty_dict(self):
        self.assertEqual(topo_sort({}), [])

    def test_self_dependency_is_a_cycle(self):
        with self.assertRaises(CycleError):
            topo_sort({"a": ["a"]})

    def test_longer_cycle_raises(self):
        with self.assertRaises(CycleError):
            topo_sort({"a": ["b"], "b": ["c"], "c": ["a"]})

    def test_does_not_mutate_input(self):
        deps = {"b": ["a"], "a": []}
        original = {"b": ["a"], "a": []}
        topo_sort(deps)
        self.assertEqual(deps, original)
        self.assertEqual(deps["b"], ["a"])


class TestParseCsvLine(unittest.TestCase):
    def test_empty_line_is_one_empty_field(self):
        self.assertEqual(parse_csv_line(""), [""])

    def test_trailing_comma_adds_empty_field(self):
        self.assertEqual(parse_csv_line("a,"), ["a", ""])

    def test_unquoted_spaces_are_kept(self):
        self.assertEqual(parse_csv_line(" a ,b "), [" a ", "b "])

    def test_quoted_comma_and_escaped_quote(self):
        self.assertEqual(parse_csv_line('"a,b","c""d"'), ["a,b", 'c"d'])

    def test_unterminated_quote_raises(self):
        with self.assertRaises(ValueError):
            parse_csv_line('"abc')

    def test_text_after_closing_quote_raises(self):
        with self.assertRaises(ValueError):
            parse_csv_line('"ab"c')

    def test_quote_inside_unquoted_field_raises(self):
        with self.assertRaises(ValueError):
            parse_csv_line('a"b')

    def test_quoted_empty_and_middle_empty(self):
        self.assertEqual(parse_csv_line('"",'), ["", ""])
        self.assertEqual(parse_csv_line("a,,b"), ["a", "", "b"])


class TestCompareVersions(unittest.TestCase):
    def test_numeric_core_order(self):
        self.assertEqual(compare_versions("1.2.3", "1.2.10"), -1)
        self.assertEqual(compare_versions("2.0.0", "1.9.9"), 1)
        self.assertEqual(compare_versions("1.4.0", "1.4.0"), 0)

    def test_prerelease_is_lower_than_release(self):
        self.assertEqual(compare_versions("1.0.0-alpha", "1.0.0"), -1)
        self.assertEqual(compare_versions("1.0.0", "1.0.0-rc.1"), 1)

    def test_prerelease_identifier_rules(self):
        self.assertEqual(compare_versions("1.0.0-alpha", "1.0.0-alpha.1"), -1)
        self.assertEqual(compare_versions("1.0.0-alpha.1", "1.0.0-alpha.beta"), -1)
        self.assertEqual(compare_versions("1.0.0-beta.2", "1.0.0-beta.11"), -1)
        self.assertEqual(compare_versions("1.0.0-1", "1.0.0-a"), -1)
        self.assertEqual(compare_versions("1.0.0-RC", "1.0.0-rc"), -1)

    def test_leading_zeros_and_bad_shapes_raise(self):
        for bad in ("01.0.0", "1.02.0", "1.0", "1.0.0.1", "1.0.0-", "1.0.0-01", "1.0.0-a..b", "1.0.0-a_b", "", "v1.0.0"):
            with self.assertRaises(ValueError, msg=bad):
                compare_versions(bad, "1.0.0")


class TestTokenBucket(unittest.TestCase):
    def test_fractional_refill_counts(self):
        clock = [0.0]
        bucket = TokenBucket(5, 10, lambda: clock[0])
        for _ in range(5):
            self.assertTrue(bucket.allow())
        self.assertFalse(bucket.allow())
        clock[0] = 0.1
        self.assertTrue(bucket.allow())
        self.assertFalse(bucket.allow())

    def test_deny_removes_nothing_and_capacity_caps(self):
        clock = [0.0]
        bucket = TokenBucket(2, 100, lambda: clock[0])
        self.assertTrue(bucket.allow(2))
        self.assertFalse(bucket.allow(1))
        clock[0] = 10
        self.assertFalse(bucket.allow(3))
        self.assertTrue(bucket.allow(2))
        self.assertFalse(bucket.allow(1))

    def test_invalid_arguments_raise(self):
        clock = lambda: 0.0
        with self.assertRaises(ValueError):
            TokenBucket(0, 1, clock)
        with self.assertRaises(ValueError):
            TokenBucket(1, -1, clock)
        bucket = TokenBucket(1, 0, clock)
        with self.assertRaises(ValueError):
            bucket.allow(0)
        with self.assertRaises(ValueError):
            bucket.allow(-1)


class TestSplitAmount(unittest.TestCase):
    def test_largest_remainder_tie_goes_to_earlier(self):
        self.assertEqual(split_amount(100, [1, 1, 1]), [34, 33, 33])
        self.assertEqual(split_amount(1, [1, 1, 1]), [1, 0, 0])

    def test_proportional_and_zero_weights(self):
        self.assertEqual(split_amount(10, [1, 2, 3]), [2, 3, 5])
        self.assertEqual(split_amount(7, [0, 1]), [0, 7])
        self.assertEqual(split_amount(0, [2, 3]), [0, 0])

    def test_exact_for_large_integers(self):
        total = 10**30 + 1
        parts = split_amount(total, [1, 1, 1])
        self.assertEqual(sum(parts), total)
        self.assertEqual(parts[0], parts[1])
        self.assertEqual(parts[0], parts[2] + 1)

    def test_rejects_bad_inputs(self):
        with self.assertRaises(ValueError):
            split_amount(-1, [1])
        with self.assertRaises(ValueError):
            split_amount(1, [])
        with self.assertRaises(ValueError):
            split_amount(1, [0, 0])
        with self.assertRaises(ValueError):
            split_amount(1, [-1, 2])
        with self.assertRaises(ValueError):
            split_amount(1, (1, 1))
        with self.assertRaises(ValueError):
            split_amount(True, [1])


class TestWrapText(unittest.TestCase):
    def test_greedy_fill_and_any_whitespace(self):
        self.assertEqual(wrap_text("hello   world\tagain", 11), ["hello world", "again"])
        self.assertEqual(wrap_text("hi there", 8), ["hi there"])
        self.assertEqual(wrap_text("hello world", 5), ["hello", "world"])

    def test_long_word_stays_unbroken_and_empty_text(self):
        self.assertEqual(wrap_text("hi superlong word", 5), ["hi", "superlong", "word"])
        self.assertEqual(wrap_text("   \n\t", 4), [])
        self.assertEqual(wrap_text("", 4), [])

    def test_width_below_one_raises(self):
        with self.assertRaises(ValueError):
            wrap_text("a", 0)
        with self.assertRaises(ValueError):
            wrap_text("a", -3)


if __name__ == "__main__":
    unittest.main()
