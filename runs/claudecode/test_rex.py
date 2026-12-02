import os
import subprocess
import sys
import time
import unittest

import rex
from rex import RexError, compile, find_all, fullmatch, search


class RexBasicMatchingTests(unittest.TestCase):
    def test_literal_search(self): self.assertEqual(search('abc', 'xabcx').span(), (1, 4))
    def test_literal_no_match(self): self.assertIsNone(search('abc', 'ab'))
    def test_empty_pattern(self): self.assertEqual(search('', 'x').span(), (0, 0))
    def test_dot_matches_non_newline(self): self.assertEqual(search('a.c', 'a-c').span(), (0, 3))
    def test_dot_does_not_match_newline(self): self.assertIsNone(search('a.c', 'a\nc'))
    def test_class_members(self): self.assertEqual(search('[abc]+', 'xxcab').span(), (2, 5))
    def test_class_range(self): self.assertEqual(fullmatch('[a-c][0-2]', 'b2').span(), (0, 2))
    def test_class_negated(self): self.assertEqual(search('[^a]', 'ab').span(), (1, 2))
    def test_class_negated_matches_newline(self): self.assertEqual(search('[^a]', 'a\n').span(), (1, 2))
    def test_digit_escape_ascii(self): self.assertEqual(fullmatch('\\d+', '123').span(), (0, 3))
    def test_digit_escape_reject_unicode(self): self.assertIsNone(search('\\d', '١'))
    def test_word_escape_ascii(self): self.assertEqual(fullmatch('\\w+', 'Az_09').span(), (0, 5))
    def test_space_escape(self): self.assertEqual(fullmatch('\\s+', ' \t\n').span(), (0, 3))
    def test_negative_digit_escape(self): self.assertEqual(search('\\D', '1x').span(), (1, 2))
    def test_negative_word_escape(self): self.assertEqual(search('\\W', 'a-').span(), (1, 2))
    def test_negative_space_escape(self): self.assertEqual(search('\\S', ' x').span(), (1, 2))
    def test_control_escapes(self): self.assertTrue(fullmatch('\\n\\t\\r\\f\\v', '\n\t\r\f\v'))
    def test_escaped_punctuation(self): self.assertTrue(fullmatch('\\.\\+\\?', '.+?'))
    def test_anchor_start(self): self.assertEqual(search('^a', 'ba'), None)
    def test_anchor_start_success(self): self.assertEqual(search('^a', 'ab').span(), (0, 1))
    def test_anchor_end(self): self.assertEqual(search('a$', 'ba').span(), (1, 2))
    def test_dollar_not_before_newline(self): self.assertIsNone(search('a$', 'a\n'))
    def test_capturing_group(self): self.assertEqual(search('(ab)', 'zab').group(1), 'ab')
    def test_noncapturing_group(self):
        m = fullmatch('(?:ab)+', 'abab'); self.assertEqual(m.groups(), ()); self.assertEqual(m.span(), (0, 4))
    def test_alternation(self): self.assertEqual(search('cat|dog', 'a dog').span(), (2, 5))
    def test_empty_alternative(self): self.assertEqual(fullmatch('a|', '').span(), (0, 0))
    def test_empty_capture_group(self): self.assertEqual(fullmatch('()', '').groups(), ('',))
    def test_star(self): self.assertEqual(fullmatch('a*', 'aaa').span(), (0, 3))
    def test_plus(self): self.assertEqual(fullmatch('a+', 'aaa').span(), (0, 3))
    def test_question(self): self.assertEqual(fullmatch('a?', '').span(), (0, 0))
    def test_count_exact(self): self.assertEqual(fullmatch('a{3}', 'aaa').span(), (0, 3))
    def test_count_range(self): self.assertEqual(fullmatch('a{2,4}', 'aaaa').span(), (0, 4))
    def test_count_unbounded(self): self.assertEqual(fullmatch('a{2,}', 'aaaa').span(), (0, 4))
    def test_greedy_priority(self): self.assertEqual(search('a+', 'aaa').span(), (0, 3))
    def test_lazy_priority(self): self.assertEqual(search('a+?', 'aaa').span(), (0, 1))
    def test_lazy_optional(self): self.assertEqual(search('a??', 'a').span(), (0, 0))
    def test_greedy_backtracks_to_suffix(self): self.assertEqual(search('a+b', 'xaab').span(), (1, 4))
    def test_lazy_dot_example(self): self.assertEqual(search('<.+?>', '<a><b>').span(), (0, 3))
    def test_alternative_priority_whole_pattern(self):
        m = search('(a|ab)(c|bcd)', 'abcd'); self.assertEqual(m.span(), (0, 4)); self.assertEqual(m.groups(), ('a', 'bcd'))
    def test_group_last_iteration(self): self.assertEqual(search('(a|b)+', 'ab').group(1), 'b')
    def test_group_retains_prior_value(self): self.assertEqual(search('(?:(a)|b)+', 'ab').group(1), 'a')
    def test_unmatched_group_none(self): self.assertEqual(search('(a)|(b)', 'b').groups(), (None, 'b'))
    def test_fullmatch_greedy_groups(self): self.assertEqual(fullmatch('(a*)(a*)', 'aaa').groups(), ('aaa', ''))
    def test_fullmatch_lazy_groups(self): self.assertEqual(fullmatch('(a*?)(a*)', 'aaa').groups(), ('', 'aaa'))
    def test_fullmatch_alternative_backtrack(self): self.assertEqual(fullmatch('(a|ab)(c|bcd)?', 'abc').groups(), ('ab', 'c'))
    def test_fullmatch_rejects_suffix(self): self.assertIsNone(fullmatch('a', 'ab'))
    def test_group_zero(self): self.assertEqual(search('(ab)', 'zab').group(0), 'ab')
    def test_group_out_of_range(self):
        with self.assertRaises(IndexError): search('(a)', 'a').group(2)
    def test_group_negative_index(self):
        with self.assertRaises(IndexError): search('(a)', 'a').group(-1)
    def test_match_groups_empty(self): self.assertEqual(search('x', 'x').groups(), ())
    def test_pattern_group_count(self): self.assertEqual(compile('(a)(?:b)(c)').group_count, 2)
    def test_match_span(self): self.assertEqual(search('b', 'abc').span(), (1, 2))
    def test_find_all(self): self.assertEqual(find_all('a*', 'baac'), [(0, 0), (1, 3), (3, 3), (4, 4)])
    def test_find_all_non_overlapping(self): self.assertEqual(find_all('aa', 'aaaaa'), [(0, 2), (2, 4)])
    def test_find_all_empty_pattern(self): self.assertEqual(find_all('', 'ab'), [(0, 0), (1, 1), (2, 2)])
    def test_find_all_empty_advances_one(self): self.assertEqual(find_all('x*', 'ab'), [(0, 0), (1, 1), (2, 2)])
    def test_find_all_ends_at_text_length(self): self.assertEqual(find_all('b*', 'a'), [(0, 0), (1, 1)])


class RexInvalidPatternTests(unittest.TestCase):
    def assertBad(self, pattern):
        with self.assertRaises(RexError, msg=pattern): compile(pattern)
    def test_unknown_letter_escape(self): self.assertBad('\\q')
    def test_unknown_digit_escape(self): self.assertBad('\\1')
    def test_trailing_backslash(self): self.assertBad('abc\\')
    def test_unclosed_class(self): self.assertBad('[abc')
    def test_empty_class(self): self.assertBad('[]')
    def test_empty_negated_class(self): self.assertBad('[^]')
    def test_reversed_range(self): self.assertBad('[z-a]')
    def test_class_escape_range_endpoint(self): self.assertBad('[\\d-z]')
    def test_unclosed_group(self): self.assertBad('(abc')
    def test_unmatched_close_group(self): self.assertBad('abc)')
    def test_unsupported_group_prefix(self): self.assertBad('(?=a)')
    def test_quantifier_without_item(self): self.assertBad('*a')
    def test_quantifier_in_group_without_item(self): self.assertBad('(*)')
    def test_quantifier_after_alternative(self): self.assertBad('a|*')
    def test_quantifier_on_start_anchor(self): self.assertBad('^*')
    def test_quantifier_on_end_anchor(self): self.assertBad('$+')
    def test_double_star(self): self.assertBad('a**')
    def test_repeat_after_repeat(self): self.assertBad('a{2}{3}')
    def test_double_lazy_quantifier(self): self.assertBad('a+??')
    def test_unclosed_brace(self): self.assertBad('a{')
    def test_empty_lower_bound(self): self.assertBad('a{,3}')
    def test_non_digit_count(self): self.assertBad('a{x}')
    def test_reversed_count_bounds(self): self.assertBad('a{3,2}')
    def test_count_too_large(self): self.assertBad('a{1001}')
    def test_unescaped_closing_brace(self): self.assertBad('a}')
    def test_pattern_type(self):
        with self.assertRaises(TypeError): compile(None)
    def test_text_type_search(self):
        with self.assertRaises(TypeError): search('a', None)
    def test_text_type_fullmatch(self):
        with self.assertRaises(TypeError): fullmatch('a', 1)
    def test_text_type_find_all(self):
        with self.assertRaises(TypeError): find_all('a', [])
    def test_bad_non_greedy_count_format(self): self.assertBad('a{1,2,3}')
    def test_group_prefix_question_paren(self): self.assertBad('(?a)')
    def test_empty_class_escape_only_invalid(self): self.assertBad('[\\]')


class RexRobustnessTests(unittest.TestCase):
    def test_two_thousand_nested_groups(self):
        pattern = '(' * 2000 + 'a' + ')' * 2000
        self.assertEqual(fullmatch(pattern, 'a').span(), (0, 1))
    def test_hundred_thousand_text(self):
        self.assertEqual(search('z', 'a' * 100000 + 'z').span(), (100000, 100001))
    def test_count_limit_1000_valid(self): self.assertEqual(fullmatch('a{1000}', 'a' * 1000).span(), (0, 1000))
    def test_count_over_limit_invalid(self):
        with self.assertRaises(RexError): compile('a{1001}')
    def test_group_empty_repeat_terminates(self):
        self.assertTrue(fullmatch('(a*)*', 'aaa'))
    def test_empty_alternative_repeat_terminates(self):
        self.assertTrue(fullmatch('(|a)+', 'aaa'))
    def test_match_group_absent(self): self.assertIsNone(search('(x)?a', 'a').group(1))
    def test_punctuation_literal_in_class(self): self.assertEqual(fullmatch('[.*+?(){}|$[]', '[').span(), (0, 1))

    def test_speed_nested_failure(self): self._timed(lambda: search('(a+)+$', 'a' * 20000 + 'b'), 2.0)
    def test_speed_ambiguous_alternation_failure(self): self._timed(lambda: search('(a|aa)+$', 'a' * 20000 + 'b'), 2.0)
    def test_speed_multi_greedy_failure(self): self._timed(lambda: search('(x+x+)+y', 'x' * 20000), 2.0)
    def test_speed_many_stars_failure(self): self._timed(lambda: search('.*.*.*z', 'a' * 20000), 2.0)
    def test_speed_nested_star_fullmatch(self): self._timed(lambda: fullmatch('(a*)*b', 'a' * 20000), 2.0)
    def _timed(self, fn, limit):
        start = time.perf_counter(); fn(); elapsed = time.perf_counter() - start
        self.assertLess(elapsed, limit, f'{elapsed:.3f}s exceeded {limit}s')


class RexCliTests(unittest.TestCase):
    def run_cli(self, *args):
        script = os.path.join(os.path.dirname(__file__), 'rex.py')
        return subprocess.run([sys.executable, script, *args], capture_output=True, text=True, timeout=5)
    def test_cli_match_output(self):
        result = self.run_cli('a+b', 'xaab'); self.assertEqual((result.returncode, result.stdout.strip()), (0, '1 4'))
    def test_cli_no_match_output(self):
        result = self.run_cli('z', 'abc'); self.assertEqual((result.returncode, result.stdout.strip()), (1, 'no match'))
    def test_cli_invalid_pattern_output(self):
        result = self.run_cli('(', 'abc'); self.assertEqual(result.returncode, 2); self.assertEqual(result.stdout, ''); self.assertTrue(result.stderr.startswith('error: '))
    def test_module_level_functions(self):
        self.assertEqual(rex.search('b', 'abc').span(), (1, 2)); self.assertEqual(rex.fullmatch('a', 'a').span(), (0, 1)); self.assertEqual(rex.find_all('a', 'aba'), [(0, 1), (2, 3)])
    def test_reference_examples(self):
        cases = [('a+b', 'xaab', (1, 4)), ('a+?', 'aaa', (0, 1)), ('x*', 'aaa', (0, 0)), ('<.+?>', '<a><b>', (0, 3)), ('a$', 'a\n', None)]
        for p, t, expected in cases:
            match = search(p, t); self.assertEqual(None if match is None else match.span(), expected)
    def test_ascii_word_against_reference(self):
        m = search('\\w+', 'xxé_12'); self.assertEqual(m.span(), (0, 2)); self.assertEqual(m.group(), 'xx')


if __name__ == '__main__':
    unittest.main()
