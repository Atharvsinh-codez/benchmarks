"""Tests for the rex engine: syntax, errors, matching, CLI, and speed."""

import os
import subprocess
import sys
import time
import unittest

import rex
from rex import RexError, compile, find_all, fullmatch, search

ROOT = os.path.dirname(os.path.abspath(__file__))


class TestExamples(unittest.TestCase):
    def test_search_a_plus_b(self):
        match = search("a+b", "xaab")
        self.assertEqual(match.span(), (1, 4))
        self.assertEqual(match.groups(), ())

    def test_search_lazy_plus(self):
        self.assertEqual(search("a+?", "aaa").span(), (0, 1))

    def test_search_star_miss_is_empty(self):
        self.assertEqual(search("x*", "aaa").span(), (0, 0))

    def test_search_lazy_dot(self):
        self.assertEqual(search("<.+?>", "<a><b>").span(), (0, 3))

    def test_search_alternation_priority(self):
        match = search("(a|ab)(c|bcd)", "abcd")
        self.assertEqual(match.span(), (0, 4))
        self.assertEqual(match.groups(), ("a", "bcd"))

    def test_search_repeat_keeps_last_group(self):
        self.assertEqual(search("(a|b)+", "ab").groups(), ("b",))

    def test_search_group_keeps_earlier_iteration(self):
        self.assertEqual(search("(?:(a)|b)+", "ab").groups(), ("a",))

    def test_search_unused_group_is_none(self):
        match = search("(a)|(b)", "b")
        self.assertEqual(match.span(), (0, 1))
        self.assertEqual(match.groups(), (None, "b"))
        self.assertIsNone(match.group(1))
        self.assertEqual(match.group(2), "b")
        self.assertEqual(match.group(), "b")

    def test_search_email(self):
        match = search(r"(\w+)@(\w+)\.com", "mail bob@site.com now")
        self.assertEqual(match.span(), (5, 17))
        self.assertEqual(match.groups(), ("bob", "site"))

    def test_fullmatch_greedy_groups(self):
        self.assertEqual(fullmatch("(a*)(a*)", "aaa").groups(), ("aaa", ""))

    def test_fullmatch_lazy_groups(self):
        self.assertEqual(fullmatch("(a*?)(a*)", "aaa").groups(), ("", "aaa"))

    def test_fullmatch_optional_backtrack(self):
        self.assertEqual(fullmatch("(a|ab)(c|bcd)?", "abc").groups(), ("ab", "c"))

    def test_fullmatch_counted_class_fails(self):
        self.assertIsNone(fullmatch("[a-c]{2,3}", "abcd"))

    def test_dollar_does_not_match_before_newline(self):
        self.assertIsNone(search("a$", "a\n"))

    def test_negated_class_matches_newline(self):
        self.assertEqual(search("[^a]", "a\n").span(), (1, 2))

    def test_find_all_empty_and_nonempty(self):
        self.assertEqual(find_all("a*", "baac"), [(0, 0), (1, 3), (3, 3), (4, 4)])


class TestSyntax(unittest.TestCase):
    def test_literal_and_dot(self):
        self.assertEqual(search("a.c", "abca\nc").span(), (0, 3))
        self.assertIsNone(search(".", "\n"))

    def test_class_range_and_literal_dash(self):
        self.assertEqual(search("[a-c]", "xb").group(), "b")
        self.assertEqual(search("[-a]", "-").group(), "-")
        self.assertEqual(search("[a-]", "-").group(), "-")

    def test_class_escapes_and_opposites(self):
        self.assertEqual(search(r"[\d_]", "a_").group(), "_")
        self.assertEqual(search(r"\d", "x9").group(), "9")
        self.assertIsNone(search(r"\d", "٣"))
        self.assertEqual(search(r"\D", "1a").group(), "a")
        self.assertEqual(search(r"\w", " _").group(), "_")
        self.assertEqual(search(r"\s", "a\tb").group(), "\t")
        self.assertEqual(search(r"\S", " a").group(), "a")

    def test_control_and_punctuation_escapes(self):
        self.assertEqual(search(r"\n", "a\nb").group(), "\n")
        self.assertEqual(search(r"\.", "a.b").span(), (1, 2))
        self.assertIsNone(search(r"\.", "ab"))

    def test_anchors(self):
        self.assertIsNone(search("^a", "ba"))
        self.assertEqual(search("^a", "ab").span(), (0, 1))
        self.assertEqual(search("a$", "ba").span(), (1, 2))

    def test_noncapturing_and_empty_alt(self):
        self.assertEqual(compile("(?:a)(b)").group_count, 1)
        self.assertEqual(search("a|", "b").span(), (0, 0))
        self.assertEqual(search("()", "a").groups(), ("",))

    def test_counted_and_lazy(self):
        self.assertEqual(search("a{2}", "aaa").span(), (0, 2))
        self.assertEqual(search("a{2,}", "aaaa").span(), (0, 4))
        self.assertEqual(search("a{2,4}?", "aaaa").span(), (0, 2))
        self.assertEqual(fullmatch("a{2,4}?", "aaaa").span(), (0, 4))
        self.assertEqual(search("a??", "aaa").span(), (0, 0))

    def test_group_index_errors(self):
        match = search("(a)", "a")
        with self.assertRaises(IndexError):
            match.group(2)
        with self.assertRaises(IndexError):
            match.group(-1)
        with self.assertRaises(IndexError):
            match.group(True)

    def test_type_errors(self):
        with self.assertRaises(TypeError):
            compile(1)
        with self.assertRaises(TypeError):
            search("a", None)
        with self.assertRaises(TypeError):
            compile("a").search(b"a")

    def test_leftmost_not_longest(self):
        self.assertEqual(search("a|ab", "ab").span(), (0, 1))

    def test_fullmatch_is_whole_string(self):
        self.assertEqual(fullmatch("a|ab", "ab").span(), (0, 2))
        self.assertIsNone(fullmatch("a", "ab"))


class TestInvalid(unittest.TestCase):
    def _bad(self, pattern):
        with self.assertRaises(RexError):
            compile(pattern)

    def test_bad_quantifier_target(self):
        for pattern in ("*a", "(*)", "a|*", "^*", "$+", "a**", "a{2}{3}", "a+??"):
            self._bad(pattern)

    def test_bad_braces(self):
        for pattern in ("a{", "a{,3}", "a{x}", "a{3,2}", "a{1001}", "a{0,1001}", "}"):
            self._bad(pattern)

    def test_bad_classes(self):
        for pattern in ("[abc", "[]", "[^]", "[z-a]", r"[\d-z]"):
            self._bad(pattern)

    def test_bad_groups_and_escapes(self):
        for pattern in ("(", ")", "(?i)", "(?)", "\\", r"\q", r"\1"):
            self._bad(pattern)

    def test_error_is_rexerror(self):
        with self.assertRaises(RexError) as caught:
            compile("[")
        self.assertIn("class", str(caught.exception).lower())


class TestMoreMatching(unittest.TestCase):
    def test_plus_on_group(self):
        self.assertEqual(search("(ab)+", "ababx").span(), (0, 4))

    def test_nested_alternation(self):
        self.assertEqual(search("(a|b|c)", "xb").group(1), "b")

    def test_bol_only_at_zero(self):
        self.assertIsNone(search("a^b", "ab"))

    def test_word_and_space_class(self):
        self.assertEqual(search(r"\W", "a!b").group(), "!")
        self.assertEqual(search(r"\S+", "  hi ").group(), "hi")

    def test_escaped_bracket_in_class(self):
        self.assertEqual(search(r"[\]]", "]").group(), "]")

    def test_range_rejects_nothing_on_valid(self):
        self.assertEqual(search("[A-Z]", "qR").group(), "R")

    def test_empty_pattern_matches_empty(self):
        self.assertEqual(search("", "abc").span(), (0, 0))

    def test_find_all_nonoverlap(self):
        self.assertEqual(find_all("aa", "aaaa"), [(0, 2), (2, 4)])

    def test_group_count_by_open_paren(self):
        self.assertEqual(compile(r"(a)(?:b(c))").group_count, 2)

    def test_lazy_dot_star(self):
        self.assertEqual(search("a.*?b", "aaxb").span(), (0, 4))

    def test_dollar_at_end(self):
        self.assertEqual(search("c$", "abc").span(), (2, 3))

    def test_newline_class_escape(self):
        self.assertEqual(search(r"[\n]", "\n").span(), (0, 1))

    def test_quantifier_on_group(self):
        self.assertEqual(fullmatch("(a|b){3}", "abb").group(1), "b")

    def test_optional_group_absent(self):
        match = fullmatch("(a)?b", "b")
        self.assertEqual(match.groups(), (None,))
        self.assertIsNone(match.group(1))


class TestSpeed(unittest.TestCase):
    def test_speed_nested_plus(self):
        start = time.perf_counter()
        self.assertIsNone(search("(a+)+$", "a" * 20000 + "b"))
        self.assertLess(time.perf_counter() - start, 2.0)

    def test_speed_alternation_plus(self):
        start = time.perf_counter()
        self.assertIsNone(search("(a|aa)+$", "a" * 20000 + "b"))
        self.assertLess(time.perf_counter() - start, 2.0)

    def test_speed_dots(self):
        start = time.perf_counter()
        self.assertIsNone(search(".*.*.*z", "a" * 20000))
        self.assertLess(time.perf_counter() - start, 2.0)

    def test_deep_groups_do_not_raise_recursion(self):
        pattern = "(" * 2000 + "a" + ")" * 2000
        match = fullmatch(pattern, "a")
        self.assertEqual(match.group(), "a")
        self.assertEqual(compile(pattern).group_count, 2000)

    def test_long_text(self):
        text = "b" * 100000 + "a"
        self.assertEqual(search("a", text).span(), (100000, 100001))


class TestCommandLine(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run(
            [sys.executable, os.path.join(ROOT, "rex.py"), *args],
            capture_output=True,
            text=True,
        )

    def test_cli_match(self):
        result = self._run("a+b", "xaab")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "1 4\n")
        self.assertEqual(result.stderr, "")

    def test_cli_no_match(self):
        result = self._run("zzz", "abc")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "no match\n")

    def test_cli_bad_pattern(self):
        result = self._run("*a", "a")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("error: "))


if __name__ == "__main__":
    unittest.main()
