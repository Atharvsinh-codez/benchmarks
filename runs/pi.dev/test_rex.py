import random
import re
from pathlib import Path
import subprocess
import sys
import unittest

import rex


class MatchingTests(unittest.TestCase):
    def test_group_api(self):
        pattern = rex.compile(r'(a)(?:b)(c)?()')
        self.assertEqual(pattern.group_count, 3)
        m = pattern.fullmatch('ab')
        self.assertIsInstance(m, rex.Match)
        self.assertEqual(m.span(), (0, 2))
        self.assertEqual(m.group(), 'ab')
        self.assertEqual(m.group(1), 'a')
        self.assertIsNone(m.group(2))
        self.assertEqual(m.group(3), '')
        self.assertEqual(m.groups(), ('a', None, ''))
        for i in [-1, 4, 0.5]:
            with self.subTest(i=i), self.assertRaises(IndexError):
                m.group(i)

    def test_non_string_pattern(self):
        for pattern in [None, 1, b'a', ['a']]:
            with self.subTest(pattern=pattern), self.assertRaises(TypeError):
                rex.compile(pattern)

    def test_non_string_text(self):
        for method in ['fullmatch', 'search', 'find_all']:
            with self.subTest(method=method), self.assertRaises(TypeError):
                getattr(rex.compile(''), method)(b'')

    def test_compiled_pattern_reuses_without_leaking_state(self):
        pattern = rex.compile('(a)|(b)')
        self.assertEqual(pattern.search('aaa').groups(), ('a', None))
        self.assertEqual(pattern.fullmatch('b').groups(), (None, 'b'))
        self.assertIsNone(pattern.fullmatch('bb'))
        self.assertEqual(pattern.find_all('abb'), [(0, 1), (1, 2), (2, 3)])

    def test_find_all_example(self):
        self.assertEqual(rex.find_all('a*', 'baac'), [(0, 0), (1, 3), (3, 3), (4, 4)])

    def test_find_all_does_not_overlap(self):
        self.assertEqual(rex.find_all('aba', 'abababa'), [(0, 3), (4, 7)])

    def test_find_all_does_not_retry_empty_start(self):
        self.assertEqual(rex.find_all(r'|a', 'aa'), [(0, 0), (1, 1), (2, 2)])

    def test_find_all_reuses_failed_suffix_work(self):
        subprocess.run([sys.executable, '-c', "import rex; "
                        "assert rex.find_all('a+$|a', 'a'*20000+'b') == [(i,i+1) for i in range(20000)]"],
                       timeout=5, check=True)

    def test_empty_repeat_existence(self):
        for pattern, text, expected in [('(a*)*b', 'aaab', True), ('(|a)+', 'aaaa', True),
                                        ('(|a){2}', 'aaa', False), ('(^)*b', 'ab', False),
                                        ('(){3,}', '', True), ('(a?)*b', 'aa', False)]:
            with self.subTest(pattern=pattern, text=text):
                self.assertEqual(rex.fullmatch(pattern, text) is not None, expected)

    def test_deep_groups_large_text(self):
        subprocess.run([sys.executable, '-c', '''
import rex
p = rex.compile('('*2000 + 'a+' + ')'*2000)
assert p.group_count == 2000
m = p.fullmatch('a'*100000)
assert m.span() == (0,100000) and m.group(2000) == 'a'*100000
'''], timeout=5, check=True)

    def test_deterministic_comparison_with_stdlib(self):
        rng = random.Random(2345)
        letters = ('a', 'b', 'c', r'\d', '[a-z]', r'[^b]', '.')
        for _ in range(180):
            a, b, c = rng.choices(letters, k=3)
            q, r = rng.choices(('', '*', '+', '?', '{1,3}', '{2,}?'), k=2)
            prefix, suffix = rng.choice(('', '^')), rng.choice(('', '$'))
            pattern = f'{prefix}(?:({a})|({b})){q}({c}){r}{suffix}'
            text = ''.join(rng.choices('aabcc22\n', k=rng.randrange(15)))
            oracle = re.compile(pattern.replace('$', r'\Z'), re.ASCII)
            actual = rex.compile(pattern)
            with self.subTest(pattern=pattern, text=text):
                for method in ('search', 'fullmatch'):
                    want = getattr(oracle, method)(text)
                    got = getattr(actual, method)(text)
                    self.assertEqual(None if got is None else (got.span(), got.groups()),
                                     None if want is None else (want.span(), want.groups()))
                start, spans = 0, []
                while start <= len(text):
                    want = oracle.search(text, start)
                    if want is None:
                        break
                    lo, hi = want.span()
                    spans.append((lo, hi))
                    start = hi + (lo == hi)
                self.assertEqual(actual.find_all(text), spans)


# One named test per example and edge case, so failures identify the rule.
_CASES = [
    ('plus', 'search', 'a+b', 'xaab', (1, 4), ()),
    ('lazy_plus', 'search', 'a+?', 'aaa', (0, 1), ()),
    ('empty_star', 'search', 'x*', 'aaa', (0, 0), ()),
    ('lazy_dot', 'search', '<.+?>', '<a><b>', (0, 3), ()),
    ('alternation_continuation', 'search', '(a|ab)(c|bcd)', 'abcd', (0, 4), ('a', 'bcd')),
    ('last_capture', 'search', '(a|b)+', 'ab', (0, 2), ('b',)),
    ('earlier_capture_retained', 'search', '(?:(a)|b)+', 'ab', (0, 2), ('a',)),
    ('nonparticipating_capture', 'search', '(a)|(b)', 'b', (0, 1), (None, 'b')),
    ('email', 'search', r'(\w+)@(\w+)\.com', 'mail bob@site.com now', (5, 17), ('bob', 'site')),
    ('greedy_split', 'fullmatch', '(a*)(a*)', 'aaa', (0, 3), ('aaa', '')),
    ('lazy_split', 'fullmatch', '(a*?)(a*)', 'aaa', (0, 3), ('', 'aaa')),
    ('fullmatch_backoff', 'fullmatch', '(a|ab)(c|bcd)?', 'abc', (0, 3), ('ab', 'c')),
    ('bound_exceeded', 'fullmatch', '[a-c]{2,3}', 'abcd', None, ()),
    ('absolute_dollar', 'search', 'a$', 'a\n', None, ()),
    ('negated_class_newline', 'search', '[^a]', 'a\n', (1, 2), ()),
    ('absolute_start', 'search', '^a', 'ba', None, ()),
    ('end_position', 'search', '$', 'abc', (3, 3), ()),
    ('both_anchors_empty', 'fullmatch', '^$', '', (0, 0), ()),
    ('dot_excludes_newline_only', 'search', '.', '\n\r', (1, 2), ()),
    ('left_alternative_not_longest', 'search', 'a|abcd', 'abcd', (0, 1), ()),
    ('leftmost_over_alternative_priority', 'search', 'a|b', 'ba', (0, 1), ()),
    ('empty_alternative', 'search', 'a|', 'b', (0, 0), ()),
    ('empty_group', 'fullmatch', '()', '', (0, 0), ('',)),
    ('capture_opening_order', 'fullmatch', '((?:x)(y))(z)', 'xyz', (0, 3), ('xy', 'y', 'z')),
    ('capture_rollback', 'fullmatch', '((a)b|a)(c)', 'ac', (0, 2), ('a', None, 'c')),
    ('lazy_optional', 'search', '(a??)(a)', 'aa', (0, 1), ('', 'a')),
    ('greedy_optional', 'search', '(a?)(a)', 'aa', (0, 2), ('a', 'a')),
    ('exact_count', 'search', 'a{3}', 'baaaab', (1, 4), ()),
    ('zero_count', 'fullmatch', '(a){0}b', 'b', (0, 1), (None,)),
    ('max_count', 'fullmatch', 'a{1000}', 'a'*1000, (0, 1000), ()),
    ('unbounded_count', 'search', 'a{2,}', 'aaaa', (0, 4), ()),
    ('lazy_unbounded_count', 'search', 'a{2,}?', 'aaaa', (0, 2), ()),
    ('greedy_range_count', 'search', 'a{1,3}', 'aaaa', (0, 3), ()),
    ('lazy_range_count', 'search', 'a{1,3}?', 'aaaa', (0, 1), ()),
    ('bounded_capture_retention', 'fullmatch', '(?:(a)|b){2,3}', 'ab', (0, 2), ('a',)),
    ('ranges_and_digits', 'fullmatch', '[a-z0-9]+', 'a9z0', (0, 4), ()),
    ('literal_dash_at_edges', 'fullmatch', '[-a][-a][a-]', '--a', (0, 3), ()),
    ('escaped_dash_and_close_class', 'fullmatch', r'[a\-z\]\\]+', 'a-]\\z', (0, 5), ()),
    ('class_metacharacters_are_literal', 'fullmatch', '[.*+?(){}|$[^]+', '.*+?(){}|$[^', (0, 12), ()),
    ('class_digit_and_underscore', 'fullmatch', r'[\d_]+', '20_', (0, 3), ()),
    ('class_negated_escapes', 'fullmatch', r'[^\S]+[\W]', '\n\t!', (0, 3), ()),
    ('ascii_digits', 'search', r'\d', '٣7', (1, 2), ()),
    ('ascii_words', 'search', r'\w+', 'é_A7', (1, 4), ()),
    ('ascii_spaces', 'search', r'\s+', '\u2003 \n\v', (1, 4), ()),
    ('ascii_complements', 'fullmatch', r'\D\W\S', '٣é\u2003', (0, 3), ()),
    ('controls', 'fullmatch', r'\n\t\r\f\v', '\n\t\r\f\v', (0, 5), ()),
    ('literal_punctuation_escapes', 'fullmatch', r'\.\\\[\{\}\*\^\$', '.\\[{}*^$', (0, 8), ()),
    ('unicode_literal', 'search', 'é🐍', 'aé🐍', (1, 3), ()),
    ('strict_fullmatch', 'fullmatch', 'a|b', 'ab', None, ()),
    ('escaped_control_range', 'fullmatch', r'[\t-\r]+', '\n\t\r', (0, 3), ()),
]


def _matching_case(method, pattern, text, span, groups):
    def test(self):
        result = getattr(rex, method)(pattern, text)
        if span is None:
            self.assertIsNone(result)
        else:
            self.assertIsNotNone(result)
            self.assertEqual(result.span(), span)
            self.assertEqual(result.groups(), groups)
            self.assertEqual(result.group(), text[slice(*span)])
    return test


for _name, *_args in _CASES:
    setattr(MatchingTests, 'test_' + _name, _matching_case(*_args))


class InvalidTests(unittest.TestCase):
    pass


def _invalid_case(pattern):
    def test(self):
        with self.assertRaises(rex.RexError) as raised:
            rex.compile(pattern)
        self.assertTrue(str(raised.exception).strip())
    return test


for _name, _pattern in {
    'unknown_escape': r'\p', 'backreference': r'(a)\1', 'trailing_backslash': '\\',
    'unsupported_escaped_unicode': r'\é', 'unclosed_class': '[abc', 'empty_class': '[]',
    'empty_negated_class': '[^]', 'reversed_range': '[z-a]', 'escape_range_start': r'[\d-z]',
    'escape_range_end': r'[a-\w]', 'unknown_class_escape': r'[\b]',
    'open_paren': '(a', 'close_paren': 'a)', 'group_prefix': '(?=a)', 'flags': '(?i)a',
    'leading_star': '*a', 'star_in_empty_group': '(*)', 'star_on_alternative': 'a|*',
    'start_anchor_repeat': '^*', 'end_anchor_repeat': '$+', 'double_star': 'a**',
    'chained_counts': 'a{2}{3}', 'duplicate_lazy': 'a+??', 'possessive': 'a*+',
    'dangling_brace': 'a{', 'missing_lower_bound': 'a{,3}', 'non_digit_count': 'a{x}',
    'reversed_count': 'a{3,2}', 'count_too_high': 'a{1001}', 'upper_too_high': 'a{1,1001}',
    'stray_closing_brace': 'a}', 'space_in_bound': 'a{2, 3}', 'unicode_digit_bound': 'a{٢}',
}.items():
    setattr(InvalidTests, 'test_' + _name, _invalid_case(_pattern))


class CliTests(unittest.TestCase):
    def invoke(self, pattern, text):
        return subprocess.run([sys.executable, str(Path(__file__).with_name('rex.py')), pattern, text],
                              capture_output=True, text=True, timeout=5)

    def test_cli_match(self):
        run = self.invoke('a+b', 'xaab')
        self.assertEqual((run.returncode, run.stdout, run.stderr), (0, '1 4\n', ''))

    def test_cli_no_match(self):
        run = self.invoke('a$', 'aba\n')
        self.assertEqual((run.returncode, run.stdout, run.stderr), (1, 'no match\n', ''))

    def test_cli_error(self):
        run = self.invoke('[z-a]', 'a')
        self.assertEqual((run.returncode, run.stdout), (2, ''))
        self.assertRegex(run.stderr, r'^error: .+\n$')


class SpeedTests(unittest.TestCase):
    def check_speed(self, method, pattern, char, suffix=''):
        script = (f'import rex; from time import perf_counter; text = {char!r}*20000 + {suffix!r}; '
                  f't = perf_counter(); result = rex.{method}({pattern!r}, text); '
                  'assert result is None; assert perf_counter() - t < 2')
        subprocess.run([sys.executable, '-c', script], timeout=4, check=True)

    def test_nested_plus(self):
        self.check_speed('search', '(a+)+$', 'a', 'b')

    def test_overlapping_alternation(self):
        self.check_speed('search', '(a|aa)+$', 'a', 'b')

    def test_adjacent_plus_in_repeat(self):
        self.check_speed('search', '(x+x+)+y', 'x')

    def test_dot_stars(self):
        self.check_speed('search', '.*.*.*z', 'a')

    def test_nullable_nested_stars(self):
        self.check_speed('fullmatch', '(a*)*b', 'a')

    def test_failed_ambiguous_suffix_with_required_literal_present(self):
        self.check_speed('search', '(x+x+)+z$', 'x', 'z\n')
