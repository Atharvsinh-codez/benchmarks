import unittest

from corelib import CycleError, TokenBucket, compare_versions, parse_csv_line, split_amount, topo_sort, wrap_text


class TopoSortTests(unittest.TestCase):
    def test_empty(self): self.assertEqual(topo_sort({}), [])
    def test_example(self): self.assertEqual(topo_sort({'b': ['a'], 'c': [], 'a': []}), ['a', 'b', 'c'])
    def test_dependency_only_node(self): self.assertEqual(topo_sort({'b': ['a']}), ['a', 'b'])
    def test_duplicate_dependencies(self): self.assertEqual(topo_sort({'a': [], 'b': ['a', 'a']}), ['a', 'b'])
    def test_lexical_ready_choice(self): self.assertEqual(topo_sort({'z': [], 'a': [], 'm': []}), ['a', 'm', 'z'])
    def test_newly_ready_reorders_choice(self): self.assertEqual(topo_sort({'b': ['a'], 'a': [], 'c': []}), ['a', 'b', 'c'])
    def test_self_cycle(self):
        with self.assertRaises(CycleError): topo_sort({'a': ['a']})
    def test_multi_node_cycle(self):
        with self.assertRaises(CycleError): topo_sort({'a': ['b'], 'b': ['a']})
    def test_cycle_with_independent_node(self):
        with self.assertRaises(CycleError): topo_sort({'a': ['b'], 'b': ['a'], 'z': []})
    def test_does_not_mutate(self):
        d = {'b': ['a'], 'a': []}; before = {k: v[:] for k, v in d.items()}
        topo_sort(d); self.assertEqual(d, before)
    def test_accepts_tuple_and_set(self): self.assertEqual(topo_sort({'b': ('a',), 'a': set()}), ['a', 'b'])


class ParseCsvTests(unittest.TestCase):
    def test_empty_line(self): self.assertEqual(parse_csv_line(''), [''])
    def test_plain_fields(self): self.assertEqual(parse_csv_line('a,b,c'), ['a', 'b', 'c'])
    def test_keeps_unquoted_spaces(self): self.assertEqual(parse_csv_line(' a , b '), [' a ', ' b '])
    def test_trailing_comma(self): self.assertEqual(parse_csv_line('a,'), ['a', ''])
    def test_leading_comma(self): self.assertEqual(parse_csv_line(',a'), ['', 'a'])
    def test_quoted_comma(self): self.assertEqual(parse_csv_line('"a,b",c'), ['a,b', 'c'])
    def test_quoted_empty_field(self): self.assertEqual(parse_csv_line('"",x'), ['', 'x'])
    def test_doubled_quote(self): self.assertEqual(parse_csv_line('"a""b"'), ['a"b'])
    def test_quote_after_text_invalid(self):
        with self.assertRaises(ValueError): parse_csv_line('a"b')
    def test_after_closing_quote_invalid(self):
        with self.assertRaises(ValueError): parse_csv_line('"a"x')
    def test_unterminated_quote_invalid(self):
        with self.assertRaises(ValueError): parse_csv_line('"abc')
    def test_quotes_per_field(self): self.assertEqual(parse_csv_line('a,"b,c",d'), ['a', 'b,c', 'd'])
    def test_quoted_space_preserved(self): self.assertEqual(parse_csv_line('" a "'), [' a '])


class CompareVersionsTests(unittest.TestCase):
    def test_numeric_components(self): self.assertEqual(compare_versions('1.10.0', '1.9.9'), 1)
    def test_equal(self): self.assertEqual(compare_versions('1.2.3', '1.2.3'), 0)
    def test_core_less(self): self.assertEqual(compare_versions('1.2.3', '1.2.4'), -1)
    def test_prerelease_lower(self): self.assertEqual(compare_versions('1.0.0-rc', '1.0.0'), -1)
    def test_numeric_prerelease_order(self): self.assertEqual(compare_versions('1.0.0-rc.2', '1.0.0-rc.10'), -1)
    def test_numeric_vs_text(self): self.assertEqual(compare_versions('1.0.0-1', '1.0.0-a'), -1)
    def test_text_ascii_order(self): self.assertEqual(compare_versions('1.0.0-a', '1.0.0-b'), -1)
    def test_fewer_prerelease_parts_first(self): self.assertEqual(compare_versions('1.0.0-a', '1.0.0-a.0'), -1)
    def test_leading_zero_core_invalid(self):
        with self.assertRaises(ValueError): compare_versions('01.0.0', '1.0.0')
    def test_leading_zero_numeric_prerelease_invalid(self):
        with self.assertRaises(ValueError): compare_versions('1.0.0-rc.01', '1.0.0-rc.1')
    def test_missing_patch_invalid(self):
        with self.assertRaises(ValueError): compare_versions('1.2', '1.2.0')
    def test_empty_prerelease_part_invalid(self):
        with self.assertRaises(ValueError): compare_versions('1.0.0-a..b', '1.0.0')
    def test_invalid_character_invalid(self):
        with self.assertRaises(ValueError): compare_versions('1.0.0-a_b', '1.0.0')
    def test_hyphen_prerelease_identifier_allowed(self): self.assertEqual(compare_versions('1.0.0-a-b', '1.0.0-a-c'), -1)


class TokenBucketTests(unittest.TestCase):
    def test_starts_full(self):
        times = iter([0, 0]); b = TokenBucket(2, 1, lambda: next(times)); self.assertTrue(b.allow(2))
    def test_denied_removes_nothing(self):
        times = iter([0, 0, 0]); b = TokenBucket(1, 0, lambda: next(times)); self.assertFalse(b.allow(2)); self.assertTrue(b.allow(1))
    def test_fractional_refill(self):
        times = iter([0.0, 0.0, 0.5, 1.0]); b = TokenBucket(1, 1, lambda: next(times)); self.assertTrue(b.allow()); self.assertFalse(b.allow()); self.assertTrue(b.allow())
    def test_refill_caps_at_capacity(self):
        times = iter([0.0, 100.0, 100.0]); b = TokenBucket(2, 10, lambda: next(times)); self.assertTrue(b.allow(2)); self.assertFalse(b.allow())
    def test_cost_over_capacity_false(self):
        times = iter([0.0, 0.0, 0.0]); b = TokenBucket(1, 0, lambda: next(times)); self.assertFalse(b.allow(2)); self.assertTrue(b.allow())
    def test_zero_cost_invalid(self):
        b = TokenBucket(2, 0, lambda: 0)
        with self.assertRaises(ValueError): b.allow(0)
    def test_negative_cost_invalid(self):
        b = TokenBucket(2, 0, lambda: 0)
        with self.assertRaises(ValueError): b.allow(-1)
    def test_invalid_capacity(self):
        for value in (0, -1, '2'):
            with self.subTest(value=value), self.assertRaises(ValueError): TokenBucket(value, 1, lambda: 0)
    def test_invalid_refill(self):
        for value in (-1, 'x'):
            with self.subTest(value=value), self.assertRaises(ValueError): TokenBucket(2, value, lambda: 0)


class SplitAmountTests(unittest.TestCase):
    def test_example(self): self.assertEqual(split_amount(100, [1, 1, 1]), [34, 33, 33])
    def test_exact_equal_split(self): self.assertEqual(split_amount(12, [1, 2, 3]), [2, 4, 6])
    def test_largest_remainder(self): self.assertEqual(split_amount(10, [1, 1, 1]), [4, 3, 3])
    def test_ties_earlier(self): self.assertEqual(split_amount(1, [1, 1]), [1, 0])
    def test_zero_total(self): self.assertEqual(split_amount(0, [1, 2]), [0, 0])
    def test_zero_weights(self): self.assertEqual(split_amount(5, [0, 1]), [0, 5])
    def test_arbitrarily_large(self):
        n = 10 ** 80; result = split_amount(n, [1, 1, 1]); self.assertEqual(sum(result), n); self.assertEqual(result[0], n // 3 + 1)
    def test_invalid_total(self):
        for value in (-1, 1.2, True):
            with self.subTest(value=value), self.assertRaises(ValueError): split_amount(value, [1])
    def test_invalid_weights(self):
        for value in ([], [0, 0], [-1, 2], [1, 2.0], [True]):
            with self.subTest(value=value), self.assertRaises(ValueError): split_amount(3, value)
    def test_result_integer_and_same_length(self):
        out = split_amount(13, [2, 3, 4]); self.assertEqual(len(out), 3); self.assertTrue(all(type(x) is int for x in out)); self.assertEqual(sum(out), 13)


class WrapTextTests(unittest.TestCase):
    def test_empty(self): self.assertEqual(wrap_text('', 5), [])
    def test_single_word(self): self.assertEqual(wrap_text('hello', 5), ['hello'])
    def test_greedy_wrap(self): self.assertEqual(wrap_text('one two three', 7), ['one two', 'three'])
    def test_tabs_and_newlines_split_words(self): self.assertEqual(wrap_text(' a\tb\n c ', 3), ['a b', 'c'])
    def test_collapses_whitespace(self): self.assertEqual(wrap_text('a   b', 3), ['a b'])
    def test_long_word_unbroken(self): self.assertEqual(wrap_text('abcdef x', 3), ['abcdef', 'x'])
    def test_no_leading_trailing_space(self): self.assertEqual(wrap_text(' a b ', 20), ['a b'])
    def test_width_one(self): self.assertEqual(wrap_text('a bb c', 1), ['a', 'bb', 'c'])
    def test_invalid_width(self):
        for width in (0, -1):
            with self.subTest(width=width), self.assertRaises(ValueError): wrap_text('a', width)
    def test_nonempty_line_when_first_word_too_long(self): self.assertEqual(wrap_text('long', 2), ['long'])


if __name__ == '__main__':
    unittest.main()
