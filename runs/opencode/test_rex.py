import os
import re
import subprocess
import sys
import time
import unittest

import rex


ROOT = os.path.dirname(os.path.abspath(__file__))


def run_python(code, timeout=10):
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def run_rex_cli(pattern, text, timeout=10):
    return subprocess.run(
        [sys.executable, "rex.py", pattern, text],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


class ApiTests(unittest.TestCase):
    def test_compile_requires_a_string(self):
        for bad in (None, 3, b"a"):
            with self.assertRaises(TypeError):
                rex.compile(bad)

    def test_search_requires_text_string(self):
        with self.assertRaises(TypeError):
            rex.search("a", None)
        with self.assertRaises(TypeError):
            rex.compile("a").search(3)

    def test_fullmatch_requires_text_string(self):
        with self.assertRaises(TypeError):
            rex.fullmatch("a", None)
        with self.assertRaises(TypeError):
            rex.compile("a").fullmatch(3)

    def test_find_all_requires_text_string(self):
        with self.assertRaises(TypeError):
            rex.find_all("a", None)
        with self.assertRaises(TypeError):
            rex.compile("a").find_all(3)

    def test_group_count(self):
        self.assertEqual(rex.compile("abc").group_count, 0)
        self.assertEqual(rex.compile("(a)(b)(c)").group_count, 3)
        self.assertEqual(rex.compile("(?:a)(b)").group_count, 1)
        self.assertEqual(rex.compile("((a)(b))").group_count, 3)

    def test_match_span_and_group_zero(self):
        match = rex.search("b+", "abbc")
        self.assertEqual(match.span(), (1, 3))
        self.assertEqual(match.group(), "bb")
        self.assertEqual(match.group(0), "bb")

    def test_groups_returns_groups_one_to_count(self):
        match = rex.search("((a)(b))", "ab")
        self.assertEqual(match.groups(), ("ab", "a", "b"))
        self.assertEqual(rex.search("a", "a").groups(), ())

    def test_non_participating_group_is_none(self):
        match = rex.search("(a)|(b)", "b")
        self.assertEqual(match.group(1), None)
        self.assertEqual(match.group(2), "b")
        self.assertEqual(match.groups(), (None, "b"))

    def test_group_out_of_range_raises_index_error(self):
        match = rex.search("(a)", "a")
        for index in (-1, 2, 3):
            with self.assertRaises(IndexError):
                match.group(index)

    def test_module_functions_match_methods(self):
        self.assertEqual(rex.search("a", "ba").span(), (1, 2))
        self.assertEqual(rex.fullmatch("a", "a").span(), (0, 1))
        self.assertEqual(rex.find_all("a", "aba"), [(0, 1), (2, 3)])


class SyntaxTests(unittest.TestCase):
    def test_literal_characters(self):
        self.assertEqual(rex.fullmatch("abc", "abc").span(), (0, 3))
        self.assertIsNone(rex.fullmatch("abc", "abd"))

    def test_dot_excludes_newline(self):
        self.assertEqual(rex.fullmatch(".", "x").span(), (0, 1))
        self.assertIsNone(rex.fullmatch(".", "\n"))
        self.assertEqual(rex.search(".", "a\nb").span(), (0, 1))

    def test_dot_matches_unicode(self):
        self.assertEqual(rex.fullmatch(".", "\u00e9").span(), (0, 1))

    def test_non_capturing_group_can_be_quantified(self):
        patterns = ["(?:a*)+", "(?:a*)?b", "(?:ab)*", "(?:a+){2}", "(?:a??)+"]
        for pattern in patterns:
            compiled = rex.compile(pattern)
            self.assertEqual(compiled.group_count, 0, pattern)
            reference = re.compile(pattern, re.ASCII)
            for text in ("", "a", "b", "ab", "aaa"):
                expected = reference.fullmatch(text)
                actual = compiled.fullmatch(text)
                self.assertEqual(
                    actual is not None, expected is not None,
                    (pattern, text),
                )

    def test_quantified_non_capturing_group_keeps_inner_captures(self):
        match = rex.search("(?:(a)|b)+", "ab")
        self.assertEqual(match.span(), (0, 2))
        self.assertEqual(match.groups(), ("a",))

    def test_character_class_literals(self):
        self.assertEqual(rex.fullmatch("[abc]", "b").span(), (0, 1))
        self.assertIsNone(rex.fullmatch("[abc]", "d"))

    def test_character_class_ranges(self):
        self.assertEqual(rex.fullmatch("[a-z0-9]+", "abz09").span(), (0, 5))
        self.assertIsNone(rex.fullmatch("[a-z]", "A"))

    def test_negated_character_class(self):
        self.assertEqual(rex.fullmatch("[^abc]", "d").span(), (0, 1))
        self.assertIsNone(rex.fullmatch("[^abc]", "a"))

    def test_negated_class_matches_newline(self):
        self.assertEqual(rex.search("[^a]", "a\n").span(), (1, 2))

    def test_class_digit_escape(self):
        self.assertEqual(rex.fullmatch(r"[\d_]+", "1_2").span(), (0, 3))
        self.assertIsNone(rex.fullmatch(r"[\d]", "a"))

    def test_class_word_and_space_escapes(self):
        self.assertEqual(rex.fullmatch(r"[\w]+", "a_1").span(), (0, 3))
        self.assertEqual(rex.fullmatch(r"[\s]+", " \t\n").span(), (0, 3))
        self.assertIsNone(rex.fullmatch(r"[\w]", "-"))

    def test_opposite_escape_classes(self):
        self.assertIsNone(rex.fullmatch(r"\D", "5"))
        self.assertEqual(rex.fullmatch(r"\D", "a").span(), (0, 1))
        self.assertIsNone(rex.fullmatch(r"\W", "_"))
        self.assertEqual(rex.fullmatch(r"\W", "-").span(), (0, 1))
        self.assertIsNone(rex.fullmatch(r"\S", " "))
        self.assertEqual(rex.fullmatch(r"\S", "x").span(), (0, 1))

    def test_ascii_only_classes(self):
        self.assertIsNone(rex.fullmatch(r"\w", "\u00e9"))
        self.assertIsNone(rex.fullmatch(r"\d", "\u0661"))
        self.assertIsNone(rex.fullmatch(r"\s", "\u00a0"))
        self.assertIsNone(rex.fullmatch(r"[\w]", "\u00e9"))

    def test_control_escapes(self):
        for escape, character in (
            ("n", "\n"), ("t", "\t"), ("r", "\r"),
            ("f", "\f"), ("v", "\v"),
        ):
            self.assertEqual(
                rex.fullmatch("\\" + escape, character).span(), (0, 1)
            )
            self.assertIsNone(rex.fullmatch("\\" + escape, escape))

    def test_escaped_punctuation(self):
        for character in ".\\\\[]{}|^$()":
            match = rex.fullmatch("\\" + character, character)
            self.assertIsNotNone(match, msg=character)
            self.assertEqual(match.span(), (0, 1))

    def test_start_anchor(self):
        self.assertEqual(rex.search("^a", "a").span(), (0, 1))
        self.assertIsNone(rex.search("^a", "ba"))
        self.assertEqual(rex.search("^", "ba").span(), (0, 0))

    def test_end_anchor_is_only_at_the_very_end(self):
        self.assertEqual(rex.search("a$", "a").span(), (0, 1))
        self.assertIsNone(rex.search("a$", "a\n"))
        self.assertEqual(rex.search("$", "a\n").span(), (2, 2))

    def test_capturing_group_numbering(self):
        match = rex.fullmatch("((a)(b))", "ab")
        self.assertEqual(match.groups(), ("ab", "a", "b"))

    def test_non_capturing_group(self):
        match = rex.fullmatch("(?:(a)(?:b))", "ab")
        self.assertEqual(match.groups(), ("a",))
        self.assertEqual(match.span(), (0, 2))

    def test_alternation_prefers_left(self):
        self.assertEqual(rex.search("a|ab", "ab").span(), (0, 1))
        self.assertEqual(rex.search("ab|a", "ab").span(), (0, 2))

    def test_empty_alternatives(self):
        self.assertEqual(rex.search("a|", "b").span(), (0, 0))
        self.assertEqual(rex.search("|a", "a").span(), (0, 0))
        self.assertEqual(rex.search("(a|)", "a").span(), (0, 1))

    def test_greedy_quantifiers(self):
        self.assertEqual(rex.search("a*", "aaa").span(), (0, 3))
        self.assertEqual(rex.search("a+", "aaa").span(), (0, 3))
        self.assertEqual(rex.search("a?", "aaa").span(), (0, 1))
        self.assertEqual(rex.search(".*", "abc").span(), (0, 3))

    def test_lazy_quantifiers(self):
        self.assertEqual(rex.search("a*?", "aaa").span(), (0, 0))
        self.assertEqual(rex.search("a+?", "aaa").span(), (0, 1))
        self.assertEqual(rex.search("a??", "a").span(), (0, 0))
        self.assertEqual(rex.search(".{2,3}?", "aaaa").span(), (0, 2))

    def test_counted_repeats(self):
        self.assertEqual(rex.fullmatch("a{2}", "aa").span(), (0, 2))
        self.assertIsNone(rex.fullmatch("a{2}", "a"))
        self.assertEqual(rex.search("a{2,3}", "aaaa").span(), (0, 3))
        self.assertEqual(rex.search("a{2,}", "aaaa").span(), (0, 4))
        self.assertEqual(rex.fullmatch("a{0}", "").span(), (0, 0))

    def test_lazy_counted_repeats(self):
        self.assertEqual(rex.search("a{2,3}?", "aaaa").span(), (0, 2))
        self.assertEqual(rex.search("a{2,}?", "aaaa").span(), (0, 2))

    def test_class_hyphen_rules(self):
        for pattern, character in (
            ("[a-b-c]", "a"), ("[a-b-c]", "b"), ("[a-b-c]", "c"),
            ("[a-b-c]", "-"), ("[-a]", "-"), ("[a-]", "-"),
            ("[--a]", "]"), ("[-]", "-"),
        ):
            self.assertIsNotNone(
                rex.fullmatch(pattern, character), msg=(pattern, character)
            )
        self.assertIsNone(rex.fullmatch("[a-b-c]", "d"))
        with self.assertRaises(rex.RexError):
            rex.compile("[a--]")

    def test_caret_is_only_special_first_in_class(self):
        self.assertEqual(rex.fullmatch("[a^]", "^").span(), (0, 1))
        self.assertEqual(rex.fullmatch("[a^]", "a").span(), (0, 1))
        self.assertIsNone(rex.fullmatch("[^a]", "a"))

    def test_class_other_specials_are_literal(self):
        pattern = "[.*+?(){}|$[]"
        for character in ".*+?(){}|$[":
            self.assertIsNotNone(
                rex.fullmatch(pattern, character), msg=character
            )

    def test_class_escaped_bracket_and_backslash(self):
        self.assertEqual(rex.fullmatch(r"[\]]", "]").span(), (0, 1))
        self.assertEqual(rex.fullmatch(r"[\\]", "\\").span(), (0, 1))

    def test_unicode_literal(self):
        self.assertEqual(rex.fullmatch("\u00e9", "\u00e9").span(), (0, 1))


class InvalidPatternTests(unittest.TestCase):
    def assert_invalid(self, patterns):
        for pattern in patterns:
            with self.assertRaises(rex.RexError, msg=repr(pattern)):
                rex.compile(pattern)

    def test_invalid_escapes(self):
        self.assert_invalid([r"\a", r"\b", r"\c", r"\z", r"\0", r"\9"])

    def test_trailing_backslash(self):
        self.assert_invalid(["\\"])

    def test_unclosed_class(self):
        self.assert_invalid(["[abc", "[", "[^", "[a\\"])

    def test_empty_class(self):
        self.assert_invalid(["[]", "[^]", "[]]"])

    def test_reversed_range(self):
        self.assert_invalid(["[z-a]", "[b-a]"])

    def test_range_endpoint_class_escape(self):
        self.assert_invalid([r"[\d-z]", r"[a-\d]", r"[\w-\s]"])

    def test_unbalanced_parentheses(self):
        self.assert_invalid(["(", ")", "((a)", "(a))", "(?:a", "(?:" ])

    def test_unsupported_group_syntax(self):
        self.assert_invalid(["(?)", "(?=a)", "(?!a)", "(?P<x>a)", "(?<x>a)"])

    def test_nothing_to_repeat(self):
        self.assert_invalid(["*a", "+a", "?a", "(*)", "a|*", "{2}", "{2,3}"])

    def test_quantifier_on_anchor(self):
        self.assert_invalid(["^*", "$+", "^?", "$*"])

    def test_double_quantifier(self):
        self.assert_invalid(["a**", "a{2}{3}", "a+??", "a*??", "a?*", "a+*"])

    def test_invalid_brace_forms(self):
        self.assert_invalid(["a{", "a{,3}", "a{x}", "a{3,2}", "a{1,2,3}"])

    def test_count_above_1000(self):
        self.assert_invalid(["a{1001}", "a{0,1001}", "a{1001,}"])

    def test_unmatched_closing_brace(self):
        self.assert_invalid(["a}", "}", "a}b", "a{2}}"])

    def test_trailing_backslash_in_class(self):
        self.assert_invalid(["[a\\"])


class MatchingRuleTests(unittest.TestCase):
    def test_example_a_plus_b(self):
        match = rex.search("a+b", "xaab")
        self.assertEqual(match.span(), (1, 4))
        self.assertEqual(match.groups(), ())

    def test_example_lazy_plus(self):
        self.assertEqual(rex.search("a+?", "aaa").span(), (0, 1))

    def test_example_star_empty(self):
        self.assertEqual(rex.search("x*", "aaa").span(), (0, 0))

    def test_example_lazy_dot(self):
        self.assertEqual(rex.search("<.+?>", "<a><b>").span(), (0, 3))

    def test_example_alternation_and_groups(self):
        match = rex.search("(a|ab)(c|bcd)", "abcd")
        self.assertEqual(match.span(), (0, 4))
        self.assertEqual(match.groups(), ("a", "bcd"))

    def test_example_last_iteration_capture(self):
        match = rex.search("(a|b)+", "ab")
        self.assertEqual(match.span(), (0, 2))
        self.assertEqual(match.groups(), ("b",))

    def test_example_group_keeps_earlier_value(self):
        match = rex.search("(?:(a)|b)+", "ab")
        self.assertEqual(match.span(), (0, 2))
        self.assertEqual(match.groups(), ("a",))

    def test_example_unmatched_group(self):
        match = rex.search("(a)|(b)", "b")
        self.assertEqual(match.span(), (0, 1))
        self.assertEqual(match.groups(), (None, "b"))

    def test_example_email(self):
        match = rex.search(r"(\w+)@(\w+)\.com", "mail bob@site.com now")
        self.assertEqual(match.span(), (5, 17))
        self.assertEqual(match.groups(), ("bob", "site"))

    def test_example_fullmatch_greedy(self):
        match = rex.fullmatch("(a*)(a*)", "aaa")
        self.assertEqual(match.span(), (0, 3))
        self.assertEqual(match.groups(), ("aaa", ""))

    def test_example_fullmatch_lazy(self):
        match = rex.fullmatch("(a*?)(a*)", "aaa")
        self.assertEqual(match.span(), (0, 3))
        self.assertEqual(match.groups(), ("", "aaa"))

    def test_example_fullmatch_alternation(self):
        match = rex.fullmatch("(a|ab)(c|bcd)?", "abc")
        self.assertEqual(match.span(), (0, 3))
        self.assertEqual(match.groups(), ("ab", "c"))

    def test_example_fullmatch_counted_no_match(self):
        self.assertIsNone(rex.fullmatch("[a-c]{2,3}", "abcd"))

    def test_example_end_anchor_after_newline(self):
        self.assertIsNone(rex.search("a$", "a\n"))

    def test_example_negated_class_matches_newline(self):
        self.assertEqual(rex.search("[^a]", "a\n").span(), (1, 2))

    def test_leftmost_match_wins(self):
        self.assertEqual(rex.search("a+", "baaa").span(), (1, 4))
        self.assertEqual(rex.search("b|a", "abc").span(), (0, 1))

    def test_fullmatch_requires_entire_text(self):
        self.assertEqual(rex.fullmatch("a*", "aaa").span(), (0, 3))
        self.assertIsNone(rex.fullmatch("a*", "aaab"))
        self.assertIsNone(rex.fullmatch("a", "ba"))

    def test_find_all_example(self):
        self.assertEqual(
            rex.find_all("a*", "baac"),
            [(0, 0), (1, 3), (3, 3), (4, 4)],
        )

    def test_find_all_lazy_empty_matches(self):
        self.assertEqual(
            rex.find_all("a??", "a"),
            [(0, 0), (0, 1), (1, 1)],
        )
        self.assertEqual(
            rex.find_all("a*?", "aaa"),
            [(0, 0), (0, 1), (1, 1), (1, 2), (2, 2), (2, 3), (3, 3)],
        )

    def test_find_all_empty_text(self):
        self.assertEqual(rex.find_all("a*", ""), [(0, 0)])

    def test_find_all_matches_are_non_overlapping(self):
        self.assertEqual(rex.find_all("aa", "aaaaa"), [(0, 2), (2, 4)])

    def test_find_all_returns_tuples(self):
        spans = rex.find_all("a", "aa")
        self.assertEqual(spans, [(0, 1), (1, 2)])
        for span in spans:
            self.assertIsInstance(span, tuple)
            self.assertEqual(len(span), 2)


class SpeedTests(unittest.TestCase):
    def run_timed(self, code, timeout=6):
        result = run_python(
            "import time, rex\n"
            "start = time.perf_counter()\n"
            + code
            + "\nprint(time.perf_counter() - start)\n",
            timeout=timeout,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        elapsed = float(result.stdout.splitlines()[-1])
        return elapsed, result

    def test_speed_nested_plus(self):
        elapsed, result = self.run_timed(
            "m = rex.search('(a+)+$', 'a' * 20000 + 'b')\n"
            "print(m is None)\n"
        )
        self.assertLess(elapsed, 2.0)
        self.assertEqual(result.stdout.splitlines()[0], "True")

    def test_speed_alternation_repeat(self):
        elapsed, result = self.run_timed(
            "m = rex.search('(a|aa)+$', 'a' * 20000 + 'b')\n"
            "print(m is None)\n"
        )
        self.assertLess(elapsed, 2.0)
        self.assertEqual(result.stdout.splitlines()[0], "True")

    def test_speed_nested_x_plus(self):
        elapsed, result = self.run_timed(
            "m = rex.search('(x+x+)+y', 'x' * 20000)\n"
            "print(m is None)\n"
        )
        self.assertLess(elapsed, 2.0)
        self.assertEqual(result.stdout.splitlines()[0], "True")

    def test_speed_dot_star_z(self):
        elapsed, result = self.run_timed(
            "m = rex.search('.*.*.*z', 'a' * 20000)\n"
            "print(m is None)\n"
        )
        self.assertLess(elapsed, 2.0)
        self.assertEqual(result.stdout.splitlines()[0], "True")

    def test_speed_fullmatch_empty_loop(self):
        elapsed, result = self.run_timed(
            "m = rex.fullmatch('(a*)*b', 'a' * 20000)\n"
            "print(m is None)\n"
        )
        self.assertLess(elapsed, 2.0)
        self.assertEqual(result.stdout.splitlines()[0], "True")

    def test_speed_nested_counted_repeat(self):
        elapsed, result = self.run_timed(
            "m = rex.search('((((a){10}){10}){10}){10}', 'a' * 20000)\n"
            "print(m.span())\n"
        )
        self.assertLess(elapsed, 2.0)
        self.assertEqual(result.stdout.splitlines()[0], "(0, 10000)")

    def test_speed_find_all(self):
        result = run_python(
            "import time, rex\n"
            "start = time.perf_counter()\n"
            "spans = rex.find_all('a*', 'b' * 20000)\n"
            "print(time.perf_counter() - start)\n"
            "print(len(spans))\n",
            timeout=8,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(float(result.stdout.splitlines()[0]), 5.0)
        self.assertEqual(result.stdout.splitlines()[1], "20001")


class RobustnessTests(unittest.TestCase):
    def test_deeply_nested_groups(self):
        result = run_python(
            "import rex\n"
            "pattern = '(' * 2000 + 'a' + ')' * 2000\n"
            "compiled = rex.compile(pattern)\n"
            "print(compiled.group_count)\n"
            "print(compiled.search('a').span())\n",
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "2000")
        self.assertEqual(lines[1], "(0, 1)")

    def test_long_text(self):
        result = run_python(
            "import rex\n"
            "print(rex.search('a', 'a' * 100000).span())\n"
            "print(rex.fullmatch('a*', 'a' * 100000).span())\n",
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "(0, 1)")
        self.assertEqual(lines[1], "(0, 100000)")

    def test_no_forbidden_modules_are_imported(self):
        with open(os.path.join(ROOT, "rex.py"), encoding="utf-8") as handle:
            source = handle.read()
        for forbidden in ("import re", "import regex", "import fnmatch",
                          "import glob", "sre_", "eval(", "exec("):
            self.assertNotIn(forbidden, source)


class CommandLineTests(unittest.TestCase):
    def test_cli_match(self):
        result = run_rex_cli("a+b", "xaab")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "1 4")
        self.assertEqual(result.stderr, "")

    def test_cli_no_match(self):
        result = run_rex_cli("a+", "bbb")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), "no match")

    def test_cli_invalid_pattern(self):
        result = run_rex_cli("*a", "bbb")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("error: "))

    def test_cli_empty_match(self):
        result = run_rex_cli("a*", "bbb")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "0 0")


class ReferenceComparisonTests(unittest.TestCase):
    """A few broad checks against the standard library (allowed in tests)."""

    def test_random_patterns_against_re(self):
        import random

        rng = random.Random(2024)
        atoms = ["a", "b", ".", "[ab]", "[a-c]", "[^a]", r"\d", r"\w"]
        quantifiers = ["", "*", "+", "?", "*?", "+?", "{2}", "{1,3}", "{0,2}?"]
        for _ in range(150):
            parts = []
            for _ in range(rng.randrange(1, 4)):
                atom = rng.choice(atoms)
                parts.append(atom + rng.choice(quantifiers))
            pattern = "".join(parts)
            reference = re.compile(pattern, re.ASCII)
            compiled = rex.compile(pattern)
            text = "".join(
                rng.choice("abc01 _") for _ in range(rng.randrange(0, 10))
            )
            for mode in ("search", "fullmatch"):
                expected = getattr(reference, mode)(text)
                actual = getattr(compiled, mode)(text)
                self.assertEqual(
                    expected.span() if expected else None,
                    actual.span() if actual else None,
                    msg=(pattern, text, mode),
                )
            self.assertEqual(
                [m.span() for m in reference.finditer(text)],
                compiled.find_all(text),
                msg=(pattern, text),
            )


if __name__ == "__main__":
    unittest.main()
