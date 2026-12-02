"""Tests for the rex engine: syntax, errors, matching, the CLI, and speed."""

import os
import subprocess
import sys
import threading
import time
import unittest

import rex
from rex import RexError

ROOT = os.path.dirname(os.path.abspath(__file__))
REX_PY = os.path.join(ROOT, "rex.py")


def _within(fn, seconds):
    err = []
    out = []

    def run():
        try:
            out.append(fn())
        except BaseException as exc:  # noqa: BLE001
            err.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        raise AssertionError("timed out")
    if err:
        raise err[0]
    return out[0]


class TestExamples(unittest.TestCase):
    def test_search_a_plus_b(self):
        match = rex.search("a+b", "xaab")
        self.assertEqual(match.span(), (1, 4))
        self.assertEqual(match.groups(), ())

    def test_search_lazy_plus(self):
        match = rex.search("a+?", "aaa")
        self.assertEqual(match.span(), (0, 1))
        self.assertEqual(match.groups(), ())

    def test_search_star_miss(self):
        match = rex.search("x*", "aaa")
        self.assertEqual(match.span(), (0, 0))

    def test_search_lazy_dot(self):
        match = rex.search("<.+?>", "<a><b>")
        self.assertEqual(match.span(), (0, 3))

    def test_search_alternation_groups(self):
        match = rex.search("(a|ab)(c|bcd)", "abcd")
        self.assertEqual(match.span(), (0, 4))
        self.assertEqual(match.groups(), ("a", "bcd"))

    def test_search_repeat_last_group(self):
        match = rex.search("(a|b)+", "ab")
        self.assertEqual(match.span(), (0, 2))
        self.assertEqual(match.groups(), ("b",))

    def test_search_group_kept_across_iteration(self):
        match = rex.search("(?:(a)|b)+", "ab")
        self.assertEqual(match.span(), (0, 2))
        self.assertEqual(match.groups(), ("a",))

    def test_search_unmatched_alternative(self):
        match = rex.search("(a)|(b)", "b")
        self.assertEqual(match.span(), (0, 1))
        self.assertEqual(match.groups(), (None, "b"))

    def test_search_email(self):
        match = rex.search(r"(\w+)@(\w+)\.com", "mail bob@site.com now")
        self.assertEqual(match.span(), (5, 17))
        self.assertEqual(match.groups(), ("bob", "site"))

    def test_fullmatch_greedy_split(self):
        match = rex.fullmatch("(a*)(a*)", "aaa")
        self.assertEqual(match.span(), (0, 3))
        self.assertEqual(match.groups(), ("aaa", ""))

    def test_fullmatch_lazy_split(self):
        match = rex.fullmatch("(a*?)(a*)", "aaa")
        self.assertEqual(match.span(), (0, 3))
        self.assertEqual(match.groups(), ("", "aaa"))

    def test_fullmatch_optional_backtrack(self):
        match = rex.fullmatch("(a|ab)(c|bcd)?", "abc")
        self.assertEqual(match.span(), (0, 3))
        self.assertEqual(match.groups(), ("ab", "c"))

    def test_fullmatch_counted_class_fails(self):
        self.assertIsNone(rex.fullmatch("[a-c]{2,3}", "abcd"))

    def test_dollar_is_absolute_end(self):
        self.assertIsNone(rex.search("a$", "a\n"))
        self.assertIsNone(rex.fullmatch("a$", "a\n"))
        self.assertEqual(rex.search("a$", "a").span(), (0, 1))

    def test_negated_class_matches_newline(self):
        match = rex.search("[^a]", "a\n")
        self.assertEqual(match.span(), (1, 2))
        self.assertEqual(match.group(), "\n")

    def test_find_all_star(self):
        self.assertEqual(rex.find_all("a*", "baac"), [(0, 0), (1, 3), (3, 3), (4, 4)])


class TestSyntax(unittest.TestCase):
    def test_literal_and_dot(self):
        self.assertEqual(rex.search("ab", "zab").span(), (1, 3))
        self.assertEqual(rex.search("a.c", "a\nc"), None)
        self.assertEqual(rex.search("a.c", "axc").group(), "axc")

    def test_classes_and_ranges(self):
        self.assertEqual(rex.search("[abc]", "zb").group(), "b")
        self.assertEqual(rex.search("[a-z0-9]", "A9").group(), "9")
        self.assertEqual(rex.fullmatch("[a-c]{2,3}", "abc").group(), "abc")
        self.assertIsNone(rex.search("[^abc]", "b"))

    def test_class_dash_positions(self):
        self.assertEqual(rex.fullmatch("[-a]", "-").group(), "-")
        self.assertEqual(rex.fullmatch("[a-]", "-").group(), "-")
        self.assertEqual(rex.fullmatch("[a-z-]", "-").group(), "-")

    def test_shorthand_escapes(self):
        self.assertEqual(rex.fullmatch(r"\d+", "09").group(), "09")
        self.assertIsNone(rex.search(r"\d", "a"))
        self.assertEqual(rex.fullmatch(r"\w+", "A_0").group(), "A_0")
        self.assertIsNone(rex.search(r"\w", " "))
        self.assertEqual(rex.fullmatch(r"\s+", " \t\n\r\f\v").span(), (0, 6))
        self.assertEqual(rex.search(r"\D", "a1").group(), "a")
        self.assertEqual(rex.search(r"\W", " a").group(), " ")
        self.assertEqual(rex.search(r"\S", " a").group(), "a")

    def test_shorthand_is_ascii_only(self):
        self.assertIsNone(rex.search(r"\w", "é"))
        self.assertEqual(rex.search(r"\W", "é").group(), "é")

    def test_control_escapes(self):
        self.assertEqual(rex.fullmatch(r"\n\t\r\f\v", "\n\t\r\f\v").span(), (0, 5))

    def test_punctuation_escapes(self):
        self.assertEqual(rex.fullmatch(r"\.\*\+\?", ".*+?").group(), ".*+?")
        self.assertEqual(rex.fullmatch(r"\\\[\{", "\\[{").group(), "\\[{")

    def test_class_escape_and_literals(self):
        self.assertEqual(rex.fullmatch(r"[\d_]+", "1_2").group(), "1_2")
        self.assertEqual(rex.fullmatch(r"[.*+?(){}|$[]", "*").group(), "*")
        self.assertEqual(rex.fullmatch(r"[\]]", "]").group(), "]")

    def test_anchors(self):
        self.assertIsNone(rex.search("^a", "ba"))
        self.assertEqual(rex.search("^a", "ab").span(), (0, 1))
        self.assertIsNone(rex.search("a^", "a"))
        self.assertEqual(rex.fullmatch("^a$", "a").span(), (0, 1))

    def test_groups_and_noncapturing(self):
        pattern = rex.compile("(a(?:b(c))d)")
        self.assertEqual(pattern.group_count, 2)
        match = pattern.fullmatch("abcd")
        self.assertEqual(match.groups(), ("abcd", "c"))
        self.assertEqual(rex.compile("(?:a)(b)").group_count, 1)

    def test_empty_alternatives(self):
        self.assertEqual(rex.search("a|", "zzz").span(), (0, 0))
        self.assertEqual(rex.fullmatch("a|", "a").group(), "a")
        self.assertEqual(rex.fullmatch("()", "").groups(), ("",))
        self.assertEqual(rex.fullmatch("|", "").span(), (0, 0))

    def test_quantifiers(self):
        self.assertEqual(rex.fullmatch("a{3}", "aaa").span(), (0, 3))
        self.assertIsNone(rex.fullmatch("a{3}", "aa"))
        self.assertEqual(rex.search("a{2,}", "aaaa").span(), (0, 4))
        self.assertEqual(rex.search("a{2,4}", "aaaaa").span(), (0, 4))
        self.assertEqual(rex.search("a{2,4}?", "aaaaa").span(), (0, 2))
        self.assertEqual(rex.search("a{2,}?", "aaaa").span(), (0, 2))
        self.assertEqual(rex.search("a*?", "aaa").span(), (0, 0))
        self.assertEqual(rex.search("a??", "a").span(), (0, 0))

    def test_left_alternative_wins(self):
        self.assertEqual(rex.search("a|ab", "ab").span(), (0, 1))
        self.assertEqual(rex.search("ab|a", "ab").span(), (0, 2))

    def test_group_empty_versus_absent(self):
        self.assertEqual(rex.search("(a)?b", "b").groups(), (None,))
        self.assertEqual(rex.search("(a*)b", "b").groups(), ("",))
        self.assertEqual(rex.search("((a)|(b))", "b").groups(), ("b", None, "b"))


class TestInvalid(unittest.TestCase):
    def _bad(self, pattern):
        with self.assertRaises(RexError) as caught:
            rex.compile(pattern)
        self.assertTrue(str(caught.exception))

    def test_nothing_to_repeat(self):
        self._bad("*a")
        self._bad("(*)")
        self._bad("a|*")
        self._bad("+")
        self._bad("?")

    def test_anchor_quantifier(self):
        self._bad("^*")
        self._bad("$+")
        self._bad("^{2}")

    def test_stacked_quantifier(self):
        self._bad("a**")
        self._bad("a{2}{3}")
        self._bad("a+??")
        self._bad("a*?+")

    def test_bad_braces(self):
        self._bad("a{")
        self._bad("a{,3}")
        self._bad("a{x}")
        self._bad("a{3,2}")
        self._bad("a{1001}")
        self._bad("a{0,1001}")
        self._bad("a{1, 2}")
        self._bad("a}")
        self._bad("}")

    def test_classes(self):
        self._bad("[abc")
        self._bad("[]")
        self._bad("[^]")
        self._bad("[z-a]")
        self._bad(r"[\d-z]")
        self._bad(r"[a-\w]")

    def test_parentheses(self):
        self._bad("(abc")
        self._bad("abc)")
        self._bad("(?a)")
        self._bad("(?=a)")
        self._bad("(?P<name>a)")

    def test_escapes(self):
        self._bad("\\")
        self._bad(r"\a")
        self._bad(r"\1")
        self._bad(r"\b")
        self._bad("[a\\")

    def test_count_1000_is_allowed(self):
        pattern = rex.compile("a{1000}")
        self.assertIsNone(pattern.fullmatch("a" * 999))
        self.assertEqual(pattern.fullmatch("a" * 1000).span(), (0, 1000))


class TestMatchingRules(unittest.TestCase):
    def test_leftmost_not_longest(self):
        self.assertEqual(rex.search("a|ab", "xab").span(), (1, 2))

    def test_greedy_backtracks_for_fullmatch(self):
        self.assertEqual(rex.fullmatch("a+a", "aaa").span(), (0, 3))
        self.assertEqual(rex.fullmatch("(a+){2}", "aaaa").groups(), ("a",))

    def test_lazy_expands_only_as_needed(self):
        self.assertEqual(rex.search("a+?b", "aaab").span(), (0, 4))
        self.assertEqual(rex.fullmatch("a+?", "aaa").span(), (0, 3))

    def test_nested_groups_in_repeat(self):
        match = rex.search("((a)|(b))+", "ab")
        self.assertEqual(match.groups(), ("b", "a", "b"))

    def test_group_index(self):
        match = rex.search("(a)(b)", "ab")
        self.assertEqual(match.group(), "ab")
        self.assertEqual(match.group(0), "ab")
        self.assertEqual(match.group(1), "a")
        self.assertEqual(match.group(2), "b")
        with self.assertRaises(IndexError):
            match.group(3)
        with self.assertRaises(IndexError):
            match.group(-1)
        with self.assertRaises(IndexError):
            match.group(True)

    def test_module_functions(self):
        self.assertEqual(rex.search("b", "ab").span(), (1, 2))
        self.assertEqual(rex.fullmatch("ab", "ab").span(), (0, 2))
        self.assertIsNone(rex.fullmatch("ab", "abc"))
        self.assertEqual(rex.find_all("a+", "aaba"), [(0, 2), (3, 4)])

    def test_empty_pattern_and_empty_text(self):
        self.assertEqual(rex.search("", "ab").span(), (0, 0))
        self.assertEqual(rex.fullmatch("", "").span(), (0, 0))
        self.assertIsNone(rex.fullmatch("", "a"))
        self.assertEqual(rex.find_all("", "ab"), [(0, 0), (1, 1), (2, 2)])

    def test_find_all_advances_past_empty(self):
        self.assertEqual(rex.find_all("a??", "a"), [(0, 0), (1, 1)])
        self.assertEqual(rex.find_all("a*", "aaa"), [(0, 3), (3, 3)])

    def test_type_errors(self):
        with self.assertRaises(TypeError):
            rex.compile(None)
        with self.assertRaises(TypeError):
            rex.search(b"a", "a")
        with self.assertRaises(TypeError):
            rex.compile("a").search(b"a")
        with self.assertRaises(TypeError):
            rex.fullmatch("a", None)
        with self.assertRaises(TypeError):
            rex.find_all("a", 1)

    def test_no_other_exception_on_bad_pattern(self):
        for pattern in ("*", "(", "[z-a]", r"\q", "a{3,1}"):
            with self.assertRaises(RexError):
                rex.search(pattern, "abc")

    def test_dot_versus_negated_class_newline(self):
        self.assertIsNone(rex.search(".", "\n"))
        self.assertEqual(rex.search(r"[^\n]", "\n"), None)
        self.assertEqual(rex.search("[^x]", "\n").span(), (0, 1))

    def test_word_and_space_class_inside_brackets(self):
        self.assertEqual(rex.fullmatch(r"[\s\d]+", " \t3").group(), " \t3")
        self.assertIsNone(rex.fullmatch(r"[^\d]", "7"))
        self.assertEqual(rex.fullmatch(r"[^\d]", "\n").group(), "\n")


class TestRobustness(unittest.TestCase):
    def test_two_thousand_nested_groups(self):
        pattern = "(" * 2000 + "a" + ")" * 2000
        match = _within(lambda: rex.search(pattern, "za"), 5)
        self.assertEqual(match.span(), (1, 2))
        self.assertEqual(match.group(1), "a")
        self.assertEqual(match.group(2000), "a")
        self.assertEqual(len(match.groups()), 2000)

    def test_long_text_does_not_recurse_out(self):
        match = _within(lambda: rex.search("a+", "b" * 100_000), 5)
        self.assertIsNone(match)
        match = _within(lambda: rex.search("z", "a" * 100_000 + "z"), 5)
        self.assertEqual(match.span(), (100_000, 100_001))

    def test_empty_capable_fullmatch_exists(self):
        self.assertIsNotNone(rex.fullmatch("(a*)*b", "a" * 20 + "b"))
        self.assertIsNone(rex.fullmatch("(a*)*b", "a" * 20))
        self.assertIsNotNone(rex.fullmatch("()*", ""))


class TestCommandLine(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run(
            [sys.executable, REX_PY, *args],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=ROOT,
        )

    def test_cli_match(self):
        result = self._run("a+b", "xaab")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "1 4\n")
        self.assertEqual(result.stderr, "")

    def test_cli_no_match(self):
        result = self._run("a$", "a\n")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "no match\n")
        self.assertEqual(result.stderr, "")

    def test_cli_error(self):
        result = self._run("*", "abc")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("error:"))
        self.assertTrue(result.stderr.strip())

    def test_cli_email_span(self):
        result = self._run(r"(\w+)@(\w+)\.com", "mail bob@site.com now")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "5 17\n")

    def test_cli_empty_match(self):
        result = self._run("x*", "aaa")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "0 0\n")


class TestSpeed(unittest.TestCase):
    def _timed(self, fn, limit):
        started = time.perf_counter()
        value = _within(fn, limit + 1)
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, limit)
        return value

    def test_speed_nested_plus(self):
        text = "a" * 20000 + "b"
        self.assertIsNone(self._timed(lambda: rex.search("(a+)+$", text), 2))

    def test_speed_alternation_plus(self):
        text = "a" * 20000 + "b"
        self.assertIsNone(self._timed(lambda: rex.search("(a|aa)+$", text), 2))

    def test_speed_double_plus(self):
        text = "x" * 20000
        self.assertIsNone(self._timed(lambda: rex.search("(x+x+)+y", text), 2))

    def test_speed_dot_stars(self):
        text = "a" * 20000
        self.assertIsNone(self._timed(lambda: rex.search(".*.*.*z", text), 2))

    def test_speed_empty_star_fullmatch(self):
        text = "a" * 20000
        self.assertIsNone(self._timed(lambda: rex.fullmatch("(a*)*b", text), 2))


_EXTRA_SEARCH = [
    ("abc", "zzabcz", (2, 5), ()),
    ("a+", "aaaba", (0, 3), ()),
    ("a+?", "aaaba", (0, 1), ()),
    (".*", "ab", (0, 2), ()),
    (".*?", "ab", (0, 0), ()),
    ("a|b|c", "xb", (1, 2), ()),
    ("(ab)+", "ababx", (0, 4), ("ab",)),
    ("(a)|a", "a", (0, 1), ("a",)),
    (r"\d+", "id 42!", (3, 5), ()),
    (r"\s", "a b", (1, 2), ()),
    ("^b", "ab", None, None),
    ("b$", "ab", (1, 2), ()),
    ("a{0}", "xyz", (0, 0), ()),
    ("[0-9]+", "a10b", (1, 3), ()),
    ("[^0-9]+", "a10", (0, 1), ()),
    (r"a\.b", "a.b", (0, 3), ()),
    ("(?:ab)+", "abab", (0, 4), ()),
    ("(a*)b", "b", (0, 1), ("",)),
    ("(a)?", "", (0, 0), (None,)),
    ("a{1,3}", "aaaa", (0, 3), ()),
]

_EXTRA_FULL = [
    ("a+", "aaa", (0, 3), ()),
    ("a+?", "aaa", (0, 3), ()),
    ("a|ab", "ab", (0, 2), ()),
    ("(a*)(a+)", "aaa", (0, 3), ("aa", "a")),
    ("[a-c]+", "abc", (0, 3), ()),
    (r"\w+", "abc_12", (0, 6), ()),
    ("a{2,3}", "aaa", (0, 3), ()),
    ("a{2,3}?", "aaa", (0, 3), ()),
    ("^a$", "a", (0, 1), ()),
    ("()", "", (0, 0), ("",)),
]


def _search_case(pattern, text, span, groups):
    def test(self):
        match = rex.search(pattern, text)
        if span is None:
            self.assertIsNone(match)
        else:
            self.assertIsNotNone(match)
            self.assertEqual(match.span(), span)
            self.assertEqual(match.groups(), groups)

    return test


def _full_case(pattern, text, span, groups):
    def test(self):
        match = rex.fullmatch(pattern, text)
        self.assertIsNotNone(match)
        self.assertEqual(match.span(), span)
        self.assertEqual(match.groups(), groups)

    return test


for _i, _row in enumerate(_EXTRA_SEARCH):
    setattr(TestExamples, f"test_extra_search_{_i:02d}", _search_case(*_row))

for _i, _row in enumerate(_EXTRA_FULL):
    setattr(TestExamples, f"test_extra_full_{_i:02d}", _full_case(*_row))


if __name__ == "__main__":
    unittest.main()
