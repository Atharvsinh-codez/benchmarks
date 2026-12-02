import re
import subprocess
import sys
import time
import unittest

import rex


class RexTests(unittest.TestCase):
    def test_non_string_pattern(self):
        with self.assertRaises(TypeError):
            rex.compile(1)

    def test_non_string_text(self):
        with self.assertRaises(TypeError):
            rex.search("a", 1)

    def test_group_index(self):
        m = rex.search("(a)", "a")
        with self.assertRaises(IndexError):
            m.group(2)

    def test_group_zero(self):
        self.assertEqual(rex.search("(a)", "xa").group(), "a")

    def test_group_count(self):
        self.assertEqual(rex.compile("(a)(?:b)(c)").group_count, 2)

    def test_strict_dollar(self):
        self.assertIsNone(rex.search("a$", "a\n"))

    def test_huge_count_is_rex_error(self):
        with self.assertRaises(rex.RexError):
            rex.compile("a{" + "9" * 5000 + "}")

    def test_find_all_empty(self):
        self.assertEqual(rex.find_all("a*", "baac"), [(0, 0), (1, 3), (3, 3), (4, 4)])

    def test_fullmatch_alternation_backtrack(self):
        m = rex.fullmatch("(a|ab)(c|bcd)?", "abc")
        self.assertEqual(m.groups(), ("ab", "c"))

    def test_repeat_capture_retained(self):
        self.assertEqual(rex.search("(?:(a)|b)+", "ab").groups(), ("a",))

    def test_nested_two_thousand_groups(self):
        p = "(" * 2000 + "a" + ")" * 2000
        m = rex.search(p, "a")
        self.assertEqual(m.group(2000), "a")

    def test_long_text(self):
        self.assertEqual(rex.search("z", "a" * 100000 + "z").span(), (100000, 100001))

    def test_empty_quantified_terminates(self):
        self.assertIsNotNone(rex.fullmatch("(a*)*b", "aaab"))

    def test_cli_match(self):
        p = subprocess.run([sys.executable, "rex.py", "a+b", "xaab"], capture_output=True, text=True, timeout=5)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "1 4"))

    def test_cli_no_match(self):
        p = subprocess.run([sys.executable, "rex.py", "z", "abc"], capture_output=True, text=True, timeout=5)
        self.assertEqual((p.returncode, p.stdout.strip()), (1, "no match"))

    def test_cli_invalid(self):
        p = subprocess.run([sys.executable, "rex.py", "[", "abc"], capture_output=True, text=True, timeout=5)
        self.assertEqual(p.returncode, 2)
        self.assertEqual(p.stdout, "")
        self.assertTrue(p.stderr.startswith("error: "))

    def test_speed_nested_plus(self):
        start = time.perf_counter()
        self.assertIsNone(rex.search("(a+)+$", "a" * 20000 + "b"))
        self.assertLess(time.perf_counter() - start, 2)

    def test_speed_alternation(self):
        start = time.perf_counter()
        self.assertIsNone(rex.search("(a|aa)+$", "a" * 20000 + "b"))
        self.assertLess(time.perf_counter() - start, 2)

    def test_speed_overlapping_stars(self):
        start = time.perf_counter()
        self.assertIsNone(rex.search(".*.*.*z", "a" * 20000))
        self.assertLess(time.perf_counter() - start, 2)


_MATCH_CASES = [
    ("literal", "a", "xaab"), ("dot", "a.", "xaay"),
    ("dot_newline", ".", "\n"), ("class", "[abc]", "xbc"),
    ("range", "[a-z0-9]", "_A9"), ("negated", "[^abc]", "a\n"),
    ("digits", r"\d+", "ab123"), ("word", r"\w+", "ab_9"),
    ("space", r"\s+", "x \ty"), ("nondigit", r"\D+", "1abc"),
    ("nonword", r"\W+", "a! b"), ("nonspace", r"\S+", " a bc "),
    ("newline", r"\n", "a\nb"), ("tab", r"\t", "a\tb"),
    ("return", r"\r", "a\rb"), ("formfeed", r"\f", "a\fb"),
    ("verticaltab", r"\v", "a\vb"), ("escaped_dot", r"a\.b", "a.b"),
    ("escaped_slash", r"\\", "a\\b"), ("escaped_brace", r"\{", "{"),
    ("escaped_bracket", r"\[", "["), ("start_anchor", "^a", "aa"),
    ("end_anchor", "a$", "aa"), ("capture", "(a)(b)", "ab"),
    ("noncapture", "(?:ab)c", "abc"), ("alternation", "a|b", "cb"),
    ("empty_alt", "a|", "b"), ("empty_group", "()x", "x"),
    ("star", "a*", "baa"), ("plus", "a+", "baa"),
    ("question", "a?", "b"), ("exact", "a{2}", "aaa"),
    ("bounded", "a{2,3}", "aaaa"), ("unbounded", "a{2,}", "aaaa"),
    ("lazy_star", "a*?", "aaa"), ("lazy_plus", "a+?", "aaa"),
    ("lazy_question", "a??", "aaa"), ("lazy_bounded", "a{2,3}?", "aaaa"),
    ("nested_groups", "((a)(b))c", "abc"),
    ("priority", "(a|ab)(c|bcd)", "abcd"),
    ("last_capture", "(a|b)+", "ab"),
    ("retained_capture", "(?:(a)|b)+", "ab"),
    ("unmatched_capture", "(a)|(b)", "b"),
    ("email", r"(\w+)@(\w+)\.com", "mail bob@site.com now"),
    ("greedy_full", "(a*)(a*)", "aaa"),
    ("lazy_full", "(a*?)(a*)", "aaa"),
    ("backtrack_full", "(a|ab)(c|bcd)?", "abc"),
    ("count_range", "[a-c]{2,3}", "abcd"),
    ("negated_newline", "[^a]", "a\n"),
    ("hyphen_first", "[-a]+", "--a"), ("hyphen_last", "[a-]+", "a--"),
    ("escaped_hyphen", r"[a\-z]+", "a-z"),
    ("class_escape", r"[\d_]+", "a_9"),
    ("class_control", r"[\n]+", "a\n"),
    ("class_punctuation", "[.*+?(){}|$[]+", "."),
    ("zero_count", "a{0}b", "ab"),
    ("empty_text", "a*", ""),
    ("ascii_word", r"\w+", "éa"),
    ("ascii_digit", r"\d+", "٢5"),
]


def _make_match_test(pattern, text):
    def test(self):
        actual = rex.search(pattern, text)
        expected = re.search(pattern, text, re.ASCII)
        self.assertEqual(actual.span() if actual else None, expected.span() if expected else None)
        self.assertEqual(actual.groups() if actual else None, expected.groups() if expected else None)
        actual_full = rex.fullmatch(pattern, text)
        expected_full = re.fullmatch(pattern, text, re.ASCII)
        self.assertEqual(actual_full.span() if actual_full else None, expected_full.span() if expected_full else None)
        self.assertEqual(actual_full.groups() if actual_full else None, expected_full.groups() if expected_full else None)
        expected_spans = []
        pos = 0
        while pos <= len(text):
            m = re.compile(pattern, re.ASCII).search(text, pos)
            if m is None:
                break
            a, b = m.span()
            expected_spans.append((a, b))
            pos = b + (a == b)
        self.assertEqual(rex.find_all(pattern, text), expected_spans)
    return test


for _name, _pattern, _text in _MATCH_CASES:
    setattr(RexTests, "test_match_" + _name, _make_match_test(_pattern, _text))


_INVALIDS = {
    "unknown_escape": r"\q", "trailing_escape": "a\\",
    "empty_class": "[]", "empty_negated_class": "[^]",
    "unclosed_class": "[abc", "reversed_range": "[z-a]",
    "range_left_escape": r"[\d-z]", "range_right_escape": r"[a-\d]",
    "unclosed_group": "(a", "extra_close": "a)",
    "unsupported_group": "(?a)", "unfinished_group": "(?",
    "leading_star": "*a", "group_star": "(*)", "alt_star": "a|*",
    "quantified_start": "^*", "quantified_end": "$+",
    "double_star": "a**", "double_count": "a{2}{3}",
    "double_lazy": "a+??", "unclosed_count": "a{",
    "missing_lower": "a{,3}", "nondigit_count": "a{x}",
    "backwards_count": "a{3,2}", "count_too_large": "a{1001}",
    "orphan_close_brace": "a}", "orphan_open_brace": "{2}",
}


def _make_invalid_test(pattern):
    def test(self):
        with self.assertRaises(rex.RexError):
            rex.compile(pattern)
    return test


for _name, _pattern in _INVALIDS.items():
    setattr(RexTests, "test_invalid_" + _name, _make_invalid_test(_pattern))
