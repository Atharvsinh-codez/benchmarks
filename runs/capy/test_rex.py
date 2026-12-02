import os
import subprocess
import sys
import time
import unittest

import rex
from rex import RexError, compile, find_all, fullmatch, search


ROOT = os.path.dirname(os.path.abspath(__file__))


class TestRexExamples(unittest.TestCase):
    def test_search_a_plus_b(self):
        found = search("a+b", "xaab")
        self.assertEqual(found.span(), (1, 4))
        self.assertEqual(found.groups(), ())

    def test_search_lazy_plus(self):
        self.assertEqual(search("a+?", "aaa").span(), (0, 1))

    def test_search_empty_star_at_start(self):
        self.assertEqual(search("x*", "aaa").span(), (0, 0))

    def test_search_lazy_dot(self):
        self.assertEqual(search("<.+?>", "<a><b>").span(), (0, 3))

    def test_search_left_alternative_wins(self):
        found = search("(a|ab)(c|bcd)", "abcd")
        self.assertEqual(found.span(), (0, 4))
        self.assertEqual(found.groups(), ("a", "bcd"))

    def test_search_repeat_keeps_last_iteration(self):
        self.assertEqual(search("(a|b)+", "ab").groups(), ("b",))

    def test_search_group_keeps_earlier_value(self):
        self.assertEqual(search("(?:(a)|b)+", "ab").groups(), ("a",))

    def test_search_unmatched_group_is_none(self):
        self.assertEqual(search("(a)|(b)", "b").groups(), (None, "b"))

    def test_search_word_email(self):
        found = search(r"(\w+)@(\w+)\.com", "mail bob@site.com now")
        self.assertEqual(found.span(), (5, 17))
        self.assertEqual(found.groups(), ("bob", "site"))

    def test_fullmatch_greedy_and_lazy_stars(self):
        self.assertEqual(fullmatch("(a*)(a*)", "aaa").groups(), ("aaa", ""))
        self.assertEqual(fullmatch("(a*?)(a*)", "aaa").groups(), ("", "aaa"))

    def test_fullmatch_optional_backtracks(self):
        found = fullmatch("(a|ab)(c|bcd)?", "abc")
        self.assertEqual(found.span(), (0, 3))
        self.assertEqual(found.groups(), ("ab", "c"))

    def test_fullmatch_class_count_fails(self):
        self.assertIsNone(fullmatch("[a-c]{2,3}", "abcd"))

    def test_dollar_does_not_match_before_newline(self):
        self.assertIsNone(search("a$", "a\n"))

    def test_negated_class_matches_newline(self):
        self.assertEqual(search("[^a]", "a\n").span(), (1, 2))

    def test_find_all_empty_and_nonempty(self):
        self.assertEqual(find_all("a*", "baac"), [(0, 0), (1, 3), (3, 3), (4, 4)])


class TestRexSyntax(unittest.TestCase):
    def test_literals_dot_and_anchors(self):
        self.assertEqual(search("a.c", "axc").span(), (0, 3))
        self.assertIsNone(search("a.c", "a\nc"))
        self.assertEqual(search("^a", "ab").span(), (0, 1))
        self.assertIsNone(search("^a", "ba"))
        self.assertEqual(search("a$", "ba").span(), (1, 2))
        self.assertIsNone(search("a^", "a"))

    def test_ascii_escapes(self):
        self.assertEqual(search(r"\d+", "ab12c").span(), (2, 4))
        self.assertIsNone(search(r"\d", "é"))
        self.assertIsNone(search(r"\w", "é"))
        self.assertEqual(search(r"\w+", "A_b9").group(), "A_b9")
        self.assertEqual(search(r"\s", "\t\n\r\f\v ").group(), "\t")
        self.assertEqual(search(r"\n", "a\nb").span(), (1, 2))
        self.assertEqual(search(r"a\.b", "a.b").span(), (0, 3))
        self.assertIsNone(search(r"a\.b", "axb"))

    def test_classes_ranges_and_escapes(self):
        self.assertEqual(search("[a-c]+", "xabcy").group(), "abc")
        self.assertIsNone(search("[a-c]", "d"))
        self.assertEqual(search(r"[\d_]+", "_9").group(), "_9")
        self.assertEqual(search("[a-c-e]", "d-e").group(), "-")
        self.assertEqual(search("[--0]", ".").group(), ".")
        self.assertEqual(search(r"[a\-z]", "-").group(), "-")
        self.assertEqual(search(r"[\]]", "]").group(), "]")
        self.assertEqual(search("[^0-9]", "5a").span(), (1, 2))

    def test_groups_alternation_and_counts(self):
        pattern = compile("(a)(?:b)(c)")
        self.assertEqual(pattern.group_count, 2)
        self.assertEqual(pattern.search("abc").groups(), ("a", "c"))
        self.assertEqual(search("a|ab", "ab").span(), (0, 1))
        self.assertEqual(search("ab|a", "ab").span(), (0, 2))
        self.assertEqual(search("a{2,3}", "aaaa").span(), (0, 3))
        self.assertEqual(search("a{2,3}?", "aaaa").span(), (0, 2))
        self.assertEqual(search("a{0}", "b").span(), (0, 0))
        self.assertEqual(fullmatch("a{2}", "aa").span(), (0, 2))
        self.assertIsNone(fullmatch("a|b", "ab"))

    def test_group_index_and_whole_match(self):
        found = search("(a)(b)", "ab")
        self.assertEqual(found.group(), "ab")
        self.assertEqual(found.group(0), "ab")
        self.assertEqual(found.group(1), "a")
        self.assertEqual(found.groups(), ("a", "b"))
        with self.assertRaises(IndexError):
            found.group(3)
        with self.assertRaises(IndexError):
            found.group(-1)
        with self.assertRaises(IndexError):
            found.group(True)


class TestRexInvalid(unittest.TestCase):
    def _reject(self, pattern):
        with self.assertRaises(RexError):
            compile(pattern)

    def test_nothing_to_repeat(self):
        for pattern in ("*a", "(*)", "a|*", "+a", "?", "{1}"):
            self._reject(pattern)

    def test_quantifier_on_anchor_or_after_quantifier(self):
        for pattern in ("^*", "$+", "^?", "$*", "a**", "a{2}{3}", "a+??", "a+*", "a???"):
            self._reject(pattern)

    def test_bad_counted_repeats(self):
        for pattern in ("a{", "a{,3}", "a{x}", "a{3,2}", "a{1001}", "a{0,1001}", "a{1,2,3}", "a{ 1}", "}"):
            self._reject(pattern)

    def test_bad_classes(self):
        for pattern in ("[", "[abc", "[]", "[^]", "[z-a]", r"[\d-z]", r"[a-\d]", r"[\w-z]"):
            self._reject(pattern)

    def test_bad_groups_and_escapes(self):
        for pattern in ("(", "(a", "a)", "(?", "(?i)", "(?:", r"\a", r"\1", "\\", r"\ ", "(?P<n>a)"):
            self._reject(pattern)

    def test_type_errors(self):
        with self.assertRaises(TypeError):
            compile(None)
        with self.assertRaises(TypeError):
            search(1, "a")
        with self.assertRaises(TypeError):
            search("a", b"a")
        with self.assertRaises(TypeError):
            compile("a").fullmatch(None)
        with self.assertRaises(TypeError):
            find_all("a", 5)


class TestRexMatchingRules(unittest.TestCase):
    def test_leftmost_search_not_longest(self):
        self.assertEqual(search("a|ab", "xab").span(), (1, 2))
        self.assertEqual(search("b+", "aaabb").span(), (3, 5))

    def test_greedy_backtracks_for_fullmatch(self):
        self.assertEqual(fullmatch("a*a", "aaa").span(), (0, 3))
        self.assertEqual(fullmatch("a{0,2}b", "aab").span(), (0, 3))
        self.assertIsNone(fullmatch("a{0,2}b", "aaab"))

    def test_lazy_takes_fewer_then_expands(self):
        self.assertEqual(search("a*?b", "aaab").span(), (0, 4))
        self.assertEqual(search("a??a", "a").span(), (0, 1))
        self.assertEqual(fullmatch("a{2,4}?", "aaaa").span(), (0, 4))

    def test_capture_inside_repeat_and_alt(self):
        self.assertEqual(search("(?:(a)|(b))+", "ab").groups(), ("a", "b"))
        self.assertEqual(search("((a)(b))", "ab").groups(), ("ab", "a", "b"))
        self.assertEqual(search("(a)?", "b").groups(), (None,))
        self.assertEqual(search("(a)?", "").groups(), (None,))
        self.assertEqual(fullmatch("(a*)?", "").groups(), ("",))

    def test_find_all_advances_after_empty(self):
        self.assertEqual(find_all("a*", "aaa"), [(0, 3), (3, 3)])
        self.assertEqual(find_all("", "ab"), [(0, 0), (1, 1), (2, 2)])
        self.assertEqual(find_all("b", "ababa"), [(1, 2), (3, 4)])

    def test_fullmatch_is_anchored_without_extra_group(self):
        pattern = compile("a|b")
        self.assertEqual(pattern.group_count, 0)
        self.assertIsNone(pattern.fullmatch("ab"))
        self.assertEqual(pattern.fullmatch("a").span(), (0, 1))
        self.assertEqual(fullmatch("(a*)", "aaa").groups(), ("aaa",))


class TestRexCommandLine(unittest.TestCase):
    def _run(self, pattern, text):
        return subprocess.run(
            [sys.executable, os.path.join(ROOT, "rex.py"), pattern, text],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_cli_match_prints_span(self):
        result = self._run("a+b", "xaab")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "1 4\n")
        self.assertEqual(result.stderr, "")

    def test_cli_no_match(self):
        result = self._run("a$", "a\n")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "no match\n")
        self.assertEqual(result.stderr, "")

    def test_cli_invalid_pattern(self):
        result = self._run("*a", "a")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("error: "))
        self.assertIn("nothing to repeat", result.stderr)


class TestRexSpeed(unittest.TestCase):
    def test_speed_nested_plus_end(self):
        started = time.perf_counter()
        found = search("(a+)+$", "a" * 20000 + "b")
        self.assertIsNone(found)
        self.assertLess(time.perf_counter() - started, 2.0)

    def test_speed_alternation_plus_end(self):
        started = time.perf_counter()
        found = search("(a|aa)+$", "a" * 20000 + "b")
        self.assertIsNone(found)
        self.assertLess(time.perf_counter() - started, 2.0)

    def test_speed_nested_xx_plus(self):
        started = time.perf_counter()
        found = search("(x+x+)+y", "x" * 20000)
        self.assertIsNone(found)
        self.assertLess(time.perf_counter() - started, 2.0)

    def test_speed_dot_stars(self):
        started = time.perf_counter()
        found = search(".*.*.*z", "a" * 20000)
        self.assertIsNone(found)
        self.assertLess(time.perf_counter() - started, 2.0)

    def test_speed_fullmatch_empty_star(self):
        started = time.perf_counter()
        found = fullmatch("(a*)*b", "a" * 20000)
        self.assertIsNone(found)
        self.assertLess(time.perf_counter() - started, 2.0)

    def test_long_text_and_deep_groups_do_not_crash(self):
        started = time.perf_counter()
        self.assertIsNone(search("z", "a" * 100000))
        pattern = "(" * 2000 + "a" + ")" * 2000
        found = search(pattern, "xa")
        self.assertEqual(found.span(), (1, 2))
        self.assertEqual(found.group(1), "a")
        self.assertEqual(found.group(2000), "a")
        self.assertLess(time.perf_counter() - started, 5.0)


def _case(name, pattern, text, span, groups=None, full=False):
    def test(self):
        found = fullmatch(pattern, text) if full else search(pattern, text)
        if span is None:
            self.assertIsNone(found)
        else:
            self.assertIsNotNone(found)
            self.assertEqual(found.span(), span)
            if groups is not None:
                self.assertEqual(found.groups(), groups)
    test.__name__ = name
    return test


_CASES = [
    ("lit", "cat", "a cat", (2, 5), ()),
    ("dot_unicode", ".", "é", (0, 1), ()),
    ("dot_newline", ".", "\n", None, None),
    ("digit_class", r"\d", "a7", (1, 2), ()),
    ("nondigit", r"\D+", "12ab", (2, 4), ()),
    ("nonword", r"\W+", "a b", (1, 2), ()),
    ("nonspace", r"\S+", "a b", (0, 1), ()),
    ("class_neg_digit", r"[^\d]", "9a", (1, 2), ()),
    ("class_word", r"[\w]+", "é_Z", (1, 3), ()),
    ("range_same", "[a-a]", "a", (0, 1), ()),
    ("hyphen_first", "[-a]", "-", (0, 1), ()),
    ("hyphen_last", "[a-]", "-", (0, 1), ()),
    ("star_greedy", "a*", "aaa", (0, 3), ()),
    ("star_lazy", "a*?", "aaa", (0, 0), ()),
    ("plus_greedy", "a+", "baaa", (1, 4), ()),
    ("question", "a?", "b", (0, 0), ()),
    ("question_lazy", "a??", "a", (0, 0), ()),
    ("count_exact", "a{3}", "aaaa", (0, 3), ()),
    ("count_open", "a{2,}", "aaaa", (0, 4), ()),
    ("alt_empty_right", "a|", "b", (0, 0), ()),
    ("alt_empty_left", "|a", "b", (0, 0), ()),
    ("group_empty", "()", "", (0, 0), ("",)),
    ("nested", "(a(b)c)", "abc", (0, 3), ("abc", "b")),
    ("repeat_group", "(ab)+", "ababx", (0, 4), ("ab",)),
    ("optional_group", "(a)?b", "b", (0, 1), (None,)),
    ("two_groups", "(a)|(b)", "a", (0, 1), ("a", None)),
    ("anchor_both", "^abc$", "abc", (0, 3), ()),
    ("anchor_both_fail", "^abc$", "abcd", None, None),
    ("class_count", "[ab]{2}", "abx", (0, 2), ()),
    ("escape_tab", "a\\tb", "a\tb", (0, 3), ()),
    ("not_digit_newline", r"\D", "\n", (0, 1), ()),
    ("bol_only", "^", "abc", (0, 0), ()),
    ("eol_only", "$", "", (0, 0), ()),
    ("eol_at_end", "$", "a", (1, 1), ()),
    ("concat_alt", "a(b|c)d", "acd", (0, 3), ("c",)),
    ("lazy_brace", "a{1,3}?", "aaa", (0, 1), ()),
    ("noncap", "(?:a|b)+", "ba", (0, 2), ()),
    ("cap_in_noncap", "(?:(a)|b)", "b", (0, 1), (None,)),
    ("word_boundary_text", r"\w+", " hi ", (1, 3), ()),
    ("space_run", r"\s+", "a \t\nb", (1, 4), ()),
]

for _index, (_slug, _pattern, _text, _span, _groups) in enumerate(_CASES, start=1):
    _name = f"test_generated_{_index:02d}_{_slug}"
    setattr(TestRexMatchingRules, _name, _case(_name, _pattern, _text, _span, _groups))


if __name__ == "__main__":
    unittest.main()
