import itertools
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

import rex


def details(match):
    return (match.span(), match.group(), match.groups()) if match is not None else None


class SyntaxTests(unittest.TestCase):
    def hits(self, pattern, yes, no):
        compiled = rex.compile(pattern)
        for text in yes:
            with self.subTest(pattern=pattern, text=text):
                self.assertIsNotNone(compiled.fullmatch(text))
        for text in no:
            with self.subTest(pattern=pattern, text=text):
                self.assertIsNone(compiled.fullmatch(text))

    def test_literal_and_unicode(self):
        self.hits("hé🙂", ["hé🙂"], ["he🙂", "a", "hé🙂x"])

    def test_dot_excludes_only_lf(self):
        self.hits(".", ["\r", "🙂", "\0", "x"], ["\n", "", "aa"])

    def test_control_escapes(self):
        self.hits(r"\n\t\r\f\v", ["\n\t\r\f\v"], ["ntrfv", "\n \r\f\v"])

    def test_escaped_ascii_punctuation(self):
        self.hits(r"\.\[\]\\\{\}\(\)\*\?\+\^\$\|\-\#", [".[]\\{}()*?+^$|-#"], ["", "."])

    def test_ascii_digit(self):
        self.hits(r"\d", list("0129"), ["١", "３", "a", "_", "\n"])

    def test_ascii_word(self):
        self.hits(r"\w", list("AaZz0_"), ["é", "١", "-", " ", "\n"])

    def test_ascii_whitespace(self):
        self.hits(r"\s", list(" \n\t\r\f\v"), ["\u2003", "\xa0", "\x1c", "x"])

    def test_complement_digit(self):
        self.hits(r"\D", ["١", "é", "\n"], ["0", "9"])

    def test_complement_word(self):
        self.hits(r"\W", ["é", " ", "\n", "-"], ["a", "0", "_"])

    def test_complement_whitespace(self):
        self.hits(r"\S", ["\u2003", "a", "🙂"], list(" \t\n\r\f\v"))

    def test_simple_set(self):
        self.hits("[abc]", ["a", "b", "c"], ["d", "", "abc"])

    def test_class_literals(self):
        self.hits("[.*+?(){}|$[]", list(".*+?(){}|$["), ["a", "\\", "]"])

    def test_ranges(self):
        self.hits("[a-c0-2À-Â]", list("abc012ÀÁÂ"), list("d3Ã-"))

    def test_negated_class_includes_lf(self):
        self.hits("[^abc]", ["z", "é", "\n"], ["a", "b", "c", ""])

    def test_dash_literal_first_last_and_escaped(self):
        for pattern in ("[-a-z]", "[a-z-]", r"[a-z\-]"):
            self.hits(pattern, ["-", "c"], ["0", "\n"])

    def test_caret_middle_is_literal(self):
        self.hits("[a^]", ["a", "^"], ["b", "\n"])

    def test_class_escaped_bracket_and_backslash(self):
        self.hits(r"[\]\\]", ["]", "\\"], ["[", "a"])

    def test_class_positive_and_negative_escapes(self):
        self.hits(r"[\d_\n]", ["1", "_", "\n"], ["١", "a"])
        self.hits(r"[\D0]", ["a", "\n", "0", "١"], ["1", "9"])
        self.hits(r"[^\S]", ["\n", " "], ["a", "\u2003"])

    def test_anchor_start_does_not_restart_after_lf(self):
        self.assertIsNone(rex.search("^b", "a\nb"))
        self.assertEqual(rex.search("^b", "ba").span(), (0, 1))

    def test_anchor_end_strict(self):
        self.assertIsNone(rex.search("a$", "a\n"))
        self.assertEqual(rex.search("$", "a\n").span(), (2, 2))

    def test_empty_group_and_alternatives(self):
        self.assertEqual(details(rex.fullmatch("()", "")), ((0, 0), "", ("",)))
        self.assertEqual(rex.search("|x", "x").span(), (0, 0))
        self.assertEqual(rex.search("a|", "x").span(), (0, 0))

    def test_group_count_opening_order_and_noncapture(self):
        pattern = rex.compile("(a(?:b(c)))(d)")
        self.assertEqual(pattern.group_count, 3)
        self.assertEqual(pattern.fullmatch("abcd").groups(), ("abc", "c", "d"))

    def test_star_plus_and_optional(self):
        self.hits("ab*c?", ["a", "ac", "ab", "abbc"], ["", "aacc", "ba"])
        self.hits("ab+", ["ab", "abbb"], ["a", "b"])

    def test_exact_count_and_zero(self):
        self.hits("ba{3}b{0}", ["baaa"], ["ba", "baaaa", "baaab"])
        self.assertEqual(rex.fullmatch("(a){0}", "").groups(), (None,))

    def test_open_count(self):
        self.hits("a{2,}", ["aa", "aaaaa"], ["", "a", "aab"])

    def test_count_range(self):
        self.hits("[a-c]{2,3}", ["ac", "abc"], ["", "c", "aaaa", "abcd"])

    def test_count_thousand_and_leading_zero(self):
        self.hits("a{1000}", ["a"*1000], ["a"*999, "a"*1001])
        self.hits("a{002}", ["aa"], ["a", "aaa"])

    def test_lazy_star(self):
        self.assertEqual(rex.search("a*?", "aaa").span(), (0, 0))

    def test_lazy_plus(self):
        self.assertEqual(rex.search("a+?", "aaa").span(), (0, 1))

    def test_lazy_question(self):
        self.assertEqual(rex.search("a??a", "aa").span(), (0, 1))

    def test_lazy_count(self):
        self.assertEqual(rex.search("a{2,4}?", "aaaa").span(), (0, 2))
        self.assertEqual(rex.search("a{2,}?", "aaaa").span(), (0, 2))


class InvalidTests(unittest.TestCase):
    def invalid(self, *patterns):
        for pattern in patterns:
            with self.subTest(pattern=pattern), self.assertRaisesRegex(rex.RexError, r".+"):
                rex.compile(pattern)

    def test_unknown_letter_escapes(self):
        self.invalid(r"\q", r"\b", r"\x80", r"[\a]", r"\é")

    def test_unknown_digit_escapes(self):
        self.invalid(r"\1", r"\0", r"[\8]")

    def test_trailing_escape(self):
        self.invalid("\\", "[abc\\")

    def test_unclosed_class(self):
        self.invalid("[", "[abc", r"[\]")

    def test_empty_class(self):
        self.invalid("[]", "[^]")

    def test_reversed_range(self):
        self.invalid("[z-a]", "[3-0]", "[^z-a]")

    def test_multivalued_range_endpoints(self):
        self.invalid(r"[\d-z]", r"[a-\D]", r"[\w-\s]")

    def test_unbalanced_parentheses(self):
        self.invalid("(", "())", ")a", "((a)", "(?:(a)")

    def test_unsupported_groups(self):
        self.invalid("(?=a)", "(?!a)", "(?i:a)", "(?P<a>a)", "(?)")

    def test_missing_repeat_item(self):
        self.invalid("*a", "(*)", "a|*", "+", "?", "{2}", "|{1,2}")

    def test_repeat_on_anchor(self):
        self.invalid("^*", "$+", "$?", "^{2}", "${2,3}?")

    def test_consecutive_quantifiers(self):
        self.invalid("a**", "a{2}{3}", "a+??", "a???", "a++", "a{2}*")

    def test_malformed_count(self):
        self.invalid("a{", "a{,3}", "a{x}", "a{}", "a{1, 2}", "a{+2}", "a{１}", "a{1,")

    def test_reversed_count(self):
        self.invalid("a{3,2}", "a{001,0}")

    def test_counts_above_limit(self):
        self.invalid("a{1001}", "a{1001,}", "a{0,1001}", "a{" + "9"*5000 + "}")

    def test_stray_closing_braces(self):
        self.invalid("}", "a}", "a{1}}", "a|b}")

    def test_pattern_type_error(self):
        for pat in (None, 1, b"x", []):
            with self.subTest(pat=pat), self.assertRaises(TypeError):
                rex.compile(pat)

    def test_text_type_error(self):
        p = rex.compile("a")
        for call in (p.search, p.fullmatch, p.find_all):
            for text in (None, 0, b"a", []):
                with self.subTest(call=call, text=text), self.assertRaises(TypeError):
                    call(text)


class MatchTests(unittest.TestCase):
    def test_leftmost_before_longer_match(self):
        self.assertEqual(rex.search("a|bb+", "xaabbb").span(), (1, 2))

    def test_left_alternative_not_longest(self):
        self.assertEqual(rex.search("a|ab", "ab").span(), (0, 1))

    def test_later_alternative_can_finish(self):
        self.assertEqual(details(rex.search("(a|ab)(c|bcd)", "abcd")),
                         ((0, 4), "abcd", ("a", "bcd")))
        self.assertEqual(rex.fullmatch("(a|ab)(c|bcd)?", "abc").groups(), ("ab", "c"))

    def test_first_example(self):
        self.assertEqual(details(rex.search("a+b", "xaab")), ((1, 4), "aab", ()))

    def test_empty_match_beats_later_position(self):
        self.assertEqual(details(rex.search("x*", "aaa")), ((0, 0), "", ()))

    def test_lazy_html_example(self):
        self.assertEqual(details(rex.search("<.+?>", "<a><b>")), ((0, 3), "<a>", ()))

    def test_mail_example(self):
        self.assertEqual(details(rex.search(r"(\w+)@(\w+)\.com", "mail bob@site.com now")),
                         ((5, 17), "bob@site.com", ("bob", "site")))

    def test_greedy_captures(self):
        self.assertEqual(rex.fullmatch("(a*)(a*)", "aaa").groups(), ("aaa", ""))

    def test_lazy_captures(self):
        self.assertEqual(rex.fullmatch("(a*?)(a*)", "aaa").groups(), ("", "aaa"))

    def test_last_capture_in_repeat(self):
        self.assertEqual(rex.search("(a|b)+", "ab").groups(), ("b",))

    def test_capture_retained_in_skipped_iteration(self):
        self.assertEqual(rex.search("(?:(a)|b)+", "ab").groups(), ("a",))

    def test_failed_branch_does_not_leak_captures(self):
        self.assertEqual(rex.fullmatch("(?:(a)b|(a)c)", "ac").groups(), (None, "a"))

    def test_match_group_access_and_bounds(self):
        m = rex.search("(a)|(b)", "b")
        self.assertEqual((m.group(), m.group(0), m.group(1), m.group(2), m.groups()),
                         ("b", "b", None, "b", (None, "b")))
        for n in (-1, 3, 100, 1.2, "1"):
            with self.subTest(n=n), self.assertRaises(IndexError):
                m.group(n)

    def test_fullmatch_does_not_restart(self):
        self.assertIsNone(rex.fullmatch("a", "ba"))
        self.assertIsNone(rex.fullmatch("a", "ab"))

    def test_nullable_quantifier_fullmatch_existence(self):
        for pattern in ("(a*)*", "(|a)+", "(a?){2,5}", "(?:a*|b?)*c", "((a*)?){3,}"):
            python = re.compile(pattern, re.ASCII)
            for text in ("", "a", "aaa", "aaaaaa", "abc", "c", "abba"):
                with self.subTest(pattern=pattern, text=text):
                    self.assertEqual(bool(rex.fullmatch(pattern, text)), bool(python.fullmatch(text)))

    def test_find_all_examples_and_empty_advance(self):
        self.assertEqual(rex.find_all("a*", "baac"), [(0, 0), (1, 3), (3, 3), (4, 4)])
        self.assertEqual(rex.find_all("|a", "a"), [(0, 0), (1, 1)])
        self.assertEqual(rex.find_all("", ""), [(0, 0)])

    def test_find_all_no_overlaps(self):
        self.assertEqual(rex.find_all("aa", "aaaaa"), [(0, 2), (2, 4)])

    def test_find_all_anchors_stay_absolute(self):
        self.assertEqual(rex.find_all("^|.$", "abc"), [(0, 0), (2, 3)])

    def test_find_all_keeps_current_end_position(self):
        self.assertEqual(rex.find_all("a|$", "a"), [(0, 1), (1, 1)])

    def test_compiled_pattern_reuse(self):
        p = rex.compile("(a)|(b)")
        self.assertEqual(p.search("a").groups(), ("a", None))
        self.assertEqual(p.fullmatch("b").groups(), (None, "b"))
        self.assertEqual(p.find_all("aaa"), [(0, 1), (1, 2), (2, 3)])

    def test_differential_search_fullmatch_and_find_all(self):
        atoms = ("a", "b", ".", "[ab]", "[^a]", r"\s")
        quantifiers = ("", "?", "??", "+", "*?", "{2}", "{1,3}?", "{2,}")
        for i, atom in enumerate(atoms):
            for q in quantifiers:
                pattern = f"({atom}{q})(b|bb)$|(^a{q})"
                compiled = rex.compile(pattern)
                expected = re.compile(pattern.replace("$", r"\Z"), re.ASCII)
                for letters in itertools.product("ab\n", repeat=3):
                    text = "".join(letters)
                    with self.subTest(pattern=pattern, text=text, atom=i):
                        self.assertEqual(details(compiled.search(text)), details(expected.search(text)))
                        self.assertEqual(details(compiled.fullmatch(text)), details(expected.fullmatch(text)))
                        pos, spans = 0, []
                        while pos <= len(text) and (match := expected.search(text, pos)):
                            s, e = match.span()
                            spans.append((s, e))
                            pos = e + (s == e)
                        self.assertEqual(compiled.find_all(text), spans)

    def test_nested_counted_suffix_filter_differential(self):
        for pattern in ("(a{1,9}){1,9}.*?z", "(a{1,9}){1,9}.+z",
                        "((a{1,3}){1,4}){2,4}z", "(?:a{1,3}b{1,3})+?c"):
            p, q = rex.compile(pattern), re.compile(pattern, re.ASCII)
            for text in ("b"*515 + "aaaz", "b"*515 + "ababc", "b"*515 + "a"*25 + "zb"):
                with self.subTest(pattern=pattern, tail=text[515:]):
                    self.assertEqual(details(p.search(text)), details(q.search(text)))
                    self.assertEqual(details(p.fullmatch(text)), details(q.fullmatch(text)))

    def test_deeply_nested_groups_and_long_text(self):
        p = rex.compile("(" * 2000 + "a" + ")" * 2000 + "+")
        m = p.fullmatch("a" * 100000)
        self.assertEqual(m.span(), (0, 100000))
        self.assertEqual(m.groups(), ("a",) * 2000)


class CliTests(unittest.TestCase):
    def call(self, *args):
        return subprocess.run([sys.executable, str(Path(__file__).with_name("rex.py")), *args],
                              capture_output=True, text=True, timeout=3)

    def test_cli_match(self):
        result = self.call("a+b", "xaab")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "1 4\n", ""))

    def test_cli_no_match(self):
        result = self.call("z", "abc")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (1, "no match\n", ""))

    def test_cli_invalid(self):
        result = self.call("a{3,2}", "aaa")
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertRegex(result.stderr, r"\Aerror: .+\n\Z")


class SpeedTests(unittest.TestCase):
    def measured(self, method, pattern, text, limit=2):
        # A child process bounds a broken implementation as well as checking
        # elapsed time inside Python, excluding process startup.
        script = ("import sys,time,rex\n"
                  "p, char, n, tail = sys.argv[2:]\n"
                  "t = char*int(n) + tail\n"
                  "start = time.perf_counter()\n"
                  "m = getattr(rex, sys.argv[1])(p, t)\n"
                  "print(time.perf_counter()-start)\n"
                  "print(len(m) if isinstance(m,list) else m and m.span())\n")
        char = text[0]
        n = len(text) - len(text.lstrip(char))
        result = subprocess.run([sys.executable, "-c", script, method, pattern, char, str(n), text[n:]],
                                cwd=Path(__file__).resolve().parent, capture_output=True, text=True,
                                timeout=limit + 2)
        self.assertEqual(result.returncode, 0, result.stderr)
        elapsed, value = result.stdout.splitlines()
        self.assertLess(float(elapsed), limit)
        return value

    def test_speed_nested_plus(self):
        self.assertEqual(self.measured("search", "(a+)+$", "a"*20000 + "b"), "None")

    def test_speed_ambiguous_alternative(self):
        self.assertEqual(self.measured("search", "(a|aa)+$", "a"*20000 + "b"), "None")

    def test_speed_no_restart_at_each_position(self):
        self.assertEqual(self.measured("search", "(x+x+)+y", "x"*20000), "None")

    def test_speed_multiple_wildcards(self):
        self.assertEqual(self.measured("search", ".*.*.*z", "a"*20000), "None")

    def test_speed_nullable_repeat(self):
        self.assertEqual(self.measured("fullmatch", "(a*)*b", "a"*20000), "None")

    def test_speed_find_all_reuses_failed_suffixes(self):
        self.assertEqual(self.measured("find_all", "a.*z|a", "a"*20000, limit=5), "20000")

    def test_speed_nested_counted_repeat(self):
        self.assertEqual(self.measured("search", "(a{1,9}){1,9}.*z", "a"*20000), "None")

    def test_speed_counted_prefix_and_branching_loop(self):
        self.assertEqual(self.measured("search", "(a{1,9}){1,9}(a|b)*z",
                                       "a"*19998 + "cz"), "None")

    def test_speed_counted_prefix_and_nested_unbounded_loop(self):
        self.assertEqual(self.measured("search", "(a{1,9}){1,9}(a+)+$",
                                       "a"*19999 + "b"), "None")

    def test_speed_four_nested_count_ranges(self):
        self.assertEqual(self.measured("search", "((((a{1,9}){1,9}){1,9}){1,9})z",
                                       "a"*19999 + "z"), "(13438, 20000)")
