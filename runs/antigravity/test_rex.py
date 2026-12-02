"""Unit tests for rex.py."""

import os
import random
import re
import subprocess
import sys
import time
import unittest

import rex
from rex import Match, Pattern, RexError, compile as rex_compile, find_all, fullmatch, search


def _to_py_re(pat):
    out = []
    in_cls = False
    i = 0
    while i < len(pat):
        ch = pat[i]
        if ch == "\\":
            out.append(pat[i : i + 2])
            i += 2
            continue
        if in_cls:
            if ch == "]":
                in_cls = False
            out.append(ch)
        else:
            if ch == "[":
                in_cls = True
                out.append(ch)
            elif ch == "$":
                out.append(r"\Z")
            else:
                out.append(ch)
        i += 1
    return "".join(out)


class TestRexAPIAndErrors(unittest.TestCase):
    def test_compile_returns_pattern_with_group_count(self):
        p = rex_compile(r"(a)(?:b)((c))")
        self.assertIsInstance(p, Pattern)
        self.assertEqual(p.group_count, 3)

    def test_zero_groups_group_count_and_groups(self):
        p = rex_compile("abc")
        self.assertEqual(p.group_count, 0)
        m = p.search("zzabczz")
        self.assertIsInstance(m, Match)
        self.assertEqual(m.span(), (2, 5))
        self.assertEqual(m.group(), "abc")
        self.assertEqual(m.group(0), "abc")
        self.assertEqual(m.groups(), ())

    def test_group_index_out_of_range_raises_index_error(self):
        m = search("(a)(b)", "ab")
        self.assertEqual(m.group(0), "ab")
        self.assertEqual(m.group(1), "a")
        self.assertEqual(m.group(2), "b")
        with self.assertRaises(IndexError):
            m.group(-1)
        with self.assertRaises(IndexError):
            m.group(3)

    def test_non_str_pattern_or_text_raises_type_error(self):
        for bad in (123, b"abc", None, ["a"]):
            with self.assertRaises(TypeError):
                rex_compile(bad)
            with self.assertRaises(TypeError):
                search(bad, "abc")
            with self.assertRaises(TypeError):
                fullmatch(bad, "abc")
            with self.assertRaises(TypeError):
                find_all(bad, "abc")
            p = rex_compile("a")
            with self.assertRaises(TypeError):
                p.search(bad)
            with self.assertRaises(TypeError):
                p.fullmatch(bad)
            with self.assertRaises(TypeError):
                p.find_all(bad)

    def test_rex_error_has_message(self):
        with self.assertRaises(RexError) as ctx:
            rex_compile("[z-a]")
        self.assertTrue(str(ctx.exception).strip())


class TestRexSpecExamples(unittest.TestCase):
    def test_all_spec_table_examples(self):
        cases = [
            ("search", "a+b", "xaab", (1, 4), ()),
            ("search", "a+?", "aaa", (0, 1), ()),
            ("search", "x*", "aaa", (0, 0), ()),
            ("search", "<.+?>", "<a><b>", (0, 3), ()),
            ("search", "(a|ab)(c|bcd)", "abcd", (0, 4), ("a", "bcd")),
            ("search", "(a|b)+", "ab", (0, 2), ("b",)),
            ("search", "(?:(a)|b)+", "ab", (0, 2), ("a",)),
            ("search", "(a)|(b)", "b", (0, 1), (None, "b")),
            ("search", r"(\w+)@(\w+)\.com", "mail bob@site.com now", (5, 17), ("bob", "site")),
            ("fullmatch", "(a*)(a*)", "aaa", (0, 3), ("aaa", "")),
            ("fullmatch", "(a*?)(a*)", "aaa", (0, 3), ("", "aaa")),
            ("fullmatch", "(a|ab)(c|bcd)?", "abc", (0, 3), ("ab", "c")),
            ("fullmatch", "[a-c]{2,3}", "abcd", None, None),
            ("search", "a$", "a\n", None, None),
            ("search", "[^a]", "a\n", (1, 2), ()),
        ]
        for fn, pat, txt, exp_span, exp_groups in cases:
            with self.subTest(fn=fn, pat=pat, txt=txt):
                m = getattr(rex, fn)(pat, txt)
                if exp_span is None:
                    self.assertIsNone(m)
                else:
                    self.assertIsNotNone(m)
                    self.assertEqual(m.span(), exp_span)
                    self.assertEqual(m.groups(), exp_groups)

    def test_find_all_spec_example(self):
        self.assertEqual(find_all("a*", "baac"), [(0, 0), (1, 3), (3, 3), (4, 4)])


class TestRexSyntax(unittest.TestCase):
    def test_literal_characters_and_unicode(self):
        self.assertEqual(search("hello", "say hello!").span(), (4, 9))
        self.assertEqual(search("αβγ", "xαβγy").span(), (1, 4))
        self.assertEqual(search("]", "a]b").span(), (1, 2))

    def test_dot_excludes_newline(self):
        self.assertIsNone(fullmatch(".", "\n"))
        self.assertEqual(fullmatch(".", "a").span(), (0, 1))
        self.assertEqual(fullmatch(".", "\t").span(), (0, 1))
        self.assertEqual(fullmatch(".", "é").span(), (0, 1))

    def test_character_classes_and_ranges(self):
        self.assertEqual(find_all("[abc]", "xaybzc"), [(1, 2), (3, 4), (5, 6)])
        self.assertEqual(fullmatch("[a-z0-9]+", "ab09z").span(), (0, 5))
        self.assertIsNone(fullmatch("[a-z0-9]+", "ab_09"))
        self.assertEqual(fullmatch("[a-a]", "a").span(), (0, 1))

    def test_negated_class_matches_newline_and_unicode(self):
        self.assertEqual(fullmatch("[^abc]", "\n").span(), (0, 1))
        self.assertEqual(fullmatch("[^abc]", "é").span(), (0, 1))
        self.assertIsNone(fullmatch("[^abc]", "b"))

    def test_class_special_chars_are_literal(self):
        specials = ".*+?(){}|$["
        p = rex_compile(f"[{specials}]+")
        self.assertEqual(p.fullmatch(specials).span(), (0, len(specials)))

    def test_class_caret_only_negates_first(self):
        self.assertEqual(fullmatch("[a^b]+", "a^b").span(), (0, 3))
        self.assertEqual(fullmatch(r"[\^a]+", "^a").span(), (0, 2))
        self.assertIsNone(fullmatch("[^^]", "^"))
        self.assertEqual(fullmatch("[^^]", "x").span(), (0, 1))

    def test_class_dash_first_last_and_escaped(self):
        self.assertEqual(fullmatch("[-a]+", "-a-").span(), (0, 3))
        self.assertEqual(fullmatch("[a-]+", "a-a").span(), (0, 3))
        self.assertEqual(fullmatch("[-]", "-").span(), (0, 1))
        self.assertEqual(fullmatch("[^-a]", "b").span(), (0, 1))
        self.assertIsNone(fullmatch("[^-a]", "-"))
        self.assertEqual(fullmatch(r"[a\-z]+", "a-z").span(), (0, 3))
        self.assertIsNone(fullmatch(r"[a\-z]", "m"))
        self.assertEqual(fullmatch(r"[\d-]+", "1-2").span(), (0, 3))
        self.assertEqual(fullmatch(r"[-\d]+", "-9").span(), (0, 2))

    def test_class_escaped_bracket_and_backslash(self):
        self.assertEqual(fullmatch(r"[\]\\]+", r"]\]]").span(), (0, 4))

    def test_class_escapes_ascii_only(self):
        self.assertEqual(find_all(r"\d+", "a123b٤٥6"), [(1, 4), (7, 8)])
        self.assertEqual(find_all(r"\w+", "hi_1!é2"), [(0, 4), (6, 7)])
        self.assertEqual(fullmatch(r"\s+", " \t\n\r\f\v").span(), (0, 6))
        self.assertIsNone(fullmatch(r"\s", "\u00a0"))

    def test_negated_class_escapes_and_inside_brackets(self):
        self.assertEqual(fullmatch(r"\D+", "abc\né").span(), (0, 5))
        self.assertIsNone(fullmatch(r"\D", "5"))
        self.assertEqual(fullmatch(r"\W+", "!@# \né").span(), (0, 6))
        self.assertIsNone(fullmatch(r"\W", "_"))
        self.assertEqual(fullmatch(r"\S+", "abcé").span(), (0, 4))
        self.assertIsNone(fullmatch(r"\S", "\n"))
        self.assertEqual(fullmatch(r"[\d_]+", "12_3").span(), (0, 4))
        self.assertEqual(fullmatch(r"[\D0]+", "a0é").span(), (0, 3))
        self.assertIsNone(fullmatch(r"[\D0]", "1"))
        self.assertEqual(fullmatch(r"[^\D0]+", "1239").span(), (0, 4))
        self.assertIsNone(fullmatch(r"[^\D0]", "0"))
        self.assertEqual(fullmatch(r"[\d\D]+", "a1\né").span(), (0, 4))
        self.assertIsNone(search(r"[^\d\D]", "a1\né"))

    def test_control_escapes(self):
        self.assertEqual(fullmatch(r"\n\t\r\f\v", "\n\t\r\f\v").span(), (0, 5))
        self.assertEqual(fullmatch(r"[\n\t]+", "\n\t\n").span(), (0, 3))

    def test_escaped_punctuation(self):
        esc = r"\.\*\+\?\(\)\[\]\{\}\|\^\$\\"
        lit = ".*+?()[]{}|^$\\"
        self.assertEqual(fullmatch(esc, lit).span(), (0, len(lit)))

    def test_anchors_strict_positions(self):
        self.assertEqual(search("^abc", "abcdef").span(), (0, 3))
        self.assertIsNone(search("^abc", "\nabc"))
        self.assertIsNone(search("^abc", "xabc"))
        self.assertEqual(search("abc$", "xyzabc").span(), (3, 6))
        self.assertIsNone(search("abc$", "abc\n"))
        self.assertEqual(search("^$", "").span(), (0, 0))
        self.assertIsNone(search("^$", "\n"))
        self.assertEqual(find_all("^a", "aa"), [(0, 1)])
        self.assertEqual(find_all("$", "ab"), [(2, 2)])

    def test_capturing_and_non_capturing_groups_numbering(self):
        m = fullmatch("(a)(?:(b)(c))(d)", "abcd")
        self.assertEqual(m.groups(), ("a", "b", "c", "d"))
        p = rex_compile("(a)(?:(b)(c))(d)")
        self.assertEqual(p.group_count, 4)

    def test_alternation_including_empty_alternatives(self):
        self.assertEqual(fullmatch("a|", "a").span(), (0, 1))
        self.assertEqual(fullmatch("a|", "").span(), (0, 0))
        self.assertEqual(fullmatch("|a", "").span(), (0, 0))
        self.assertEqual(fullmatch("|a", "a").span(), (0, 1))
        self.assertEqual(fullmatch("()", "").groups(), ("",))
        self.assertEqual(search("a|", "a").span(), (0, 1))
        self.assertEqual(search("|a", "a").span(), (0, 0))

    def test_greedy_quantifiers(self):
        self.assertEqual(search("a*", "aaa").span(), (0, 3))
        self.assertEqual(search("a+", "baaab").span(), (1, 4))
        self.assertEqual(search("a?", "aa").span(), (0, 1))
        self.assertEqual(fullmatch("a{3}", "aaa").span(), (0, 3))
        self.assertIsNone(fullmatch("a{3}", "aa"))
        self.assertEqual(fullmatch("a{2,}", "aaaaa").span(), (0, 5))
        self.assertIsNone(fullmatch("a{2,}", "a"))
        self.assertEqual(search("a{1,3}", "aaaaa").span(), (0, 3))
        self.assertEqual(fullmatch("a{0}", "").span(), (0, 0))
        self.assertEqual(fullmatch("a{0,0}", "").span(), (0, 0))
        self.assertEqual(search("(a){0}", "a").groups(), (None,))
        self.assertEqual(fullmatch("a{1000}", "a" * 1000).span(), (0, 1000))

    def test_lazy_quantifiers(self):
        self.assertEqual(search("a*?", "aaa").span(), (0, 0))
        self.assertEqual(search("a+?", "aaa").span(), (0, 1))
        self.assertEqual(search("a??", "aaa").span(), (0, 0))
        self.assertEqual(search("a{1,3}?", "aaaaa").span(), (0, 1))
        self.assertEqual(search("a{2,}?", "aaaaa").span(), (0, 2))
        self.assertEqual(search("a{2}?", "aaa").span(), (0, 2))
        self.assertEqual(fullmatch("(a{1,3}?)(a+)", "aaaa").groups(), ("a", "aaa"))
        self.assertEqual(fullmatch("(a{2,}?)(a+)", "aaaaa").groups(), ("aa", "aaa"))


class TestRexInvalidPatterns(unittest.TestCase):
    def assertInvalid(self, pat):
        with self.assertRaises(RexError, msg=f"Expected RexError for {pat!r}"):
            rex_compile(pat)

    def test_trailing_backslash(self):
        self.assertInvalid("\\")
        self.assertInvalid("abc\\")
        self.assertInvalid("[a\\")

    def test_invalid_letter_and_digit_escapes(self):
        for bad in (r"\a", r"\b", r"\B", r"\A", r"\Z", r"\x", r"\u", r"\q", r"\0", r"\1", r"\9", r"[\a]", r"[\1]"):
            with self.subTest(pat=bad):
                self.assertInvalid(bad)

    def test_unclosed_and_empty_classes(self):
        for bad in ("[abc", "[", "[^", "[]", "[^]", "[a\\]", "[a-z"):
            with self.subTest(pat=bad):
                self.assertInvalid(bad)

    def test_reversed_range_and_class_escape_endpoint(self):
        for bad in ("[z-a]", "[9-0]", "[a--]", r"[\d-z]", r"[a-\d]", r"[\w-\s]", r"[\D-a]", r"[a-\S]"):
            with self.subTest(pat=bad):
                self.assertInvalid(bad)

    def test_unbalanced_parentheses(self):
        for bad in ("(", ")", "((a)", "(a))", "a)b", "(?:a"):
            with self.subTest(pat=bad):
                self.assertInvalid(bad)

    def test_unsupported_group_extensions(self):
        for bad in ("(?", "(?=a)", "(?!a)", "(?<=a)", "(?<!a)", "(?P<x>a)", "(?i)a", "(?#c)", "(?a)"):
            with self.subTest(pat=bad):
                self.assertInvalid(bad)

    def test_quantifier_with_nothing_to_repeat(self):
        for bad in ("*a", "+a", "?a", "(*)", "(+)", "(?)", "a|*", "a|+", "a|?", "{2}", "({2})", "a|{1,2}"):
            with self.subTest(pat=bad):
                self.assertInvalid(bad)

    def test_quantifier_on_anchor(self):
        for bad in ("^*", "^+", "^?", "^{1}", "$*", "$+", "$?", "${0,2}", "^??"):
            with self.subTest(pat=bad):
                self.assertInvalid(bad)

    def test_double_quantifiers(self):
        for bad in ("a**", "a*+", "a+*", "a++", "a+??", "a*??", "a???", "a{2}{3}", "a{2}*", "a*{2}", "a{2}??", "a{1,2}+"):
            with self.subTest(pat=bad):
                self.assertInvalid(bad)

    def test_invalid_braces_and_counts_over_1000(self):
        for bad in (
            "a{",
            "a{}",
            "a{,3}",
            "a{x}",
            "a{1,x}",
            "a{1, 2}",
            "a{ 1}",
            "a{1 }",
            "a{3,2}",
            "a{1,2,3}",
            "a{1001}",
            "a{0,1001}",
            "a{1001,}",
            "a}",
            "}",
            "a{1}}",
        ):
            with self.subTest(pat=bad):
                self.assertInvalid(bad)


class TestRexMatchingSemantics(unittest.TestCase):
    def test_leftmost_before_longer(self):
        # Match at pos 0 beats longer match at pos 1
        m = search("a|bbb", "abbb")
        self.assertEqual(m.span(), (0, 1))
        m2 = search("ab|bcd", "abcd")
        self.assertEqual(m2.span(), (0, 2))

    def test_alternation_priority_not_longest(self):
        m = search("a|ab", "ab")
        self.assertEqual(m.span(), (0, 1))
        m2 = search("ab|a", "ab")
        self.assertEqual(m2.span(), (0, 2))

    def test_capture_last_iteration_and_retention(self):
        m = fullmatch("((a)b|c)+", "abc")
        self.assertEqual(m.groups(), ("c", "a"))
        m2 = fullmatch("((a)|(b))+", "ab")
        self.assertEqual(m2.groups(), ("b", "a", "b"))
        m3 = fullmatch("(?:(a)|b)*", "bb")
        self.assertEqual(m3.groups(), (None,))
        m4 = fullmatch("(a?){2}", "a")
        self.assertEqual(m4.groups(), ("",))

    def test_find_all_non_overlapping_and_empty_matches(self):
        self.assertEqual(find_all("aa", "aaaaa"), [(0, 2), (2, 4)])
        self.assertEqual(find_all("", "ab"), [(0, 0), (1, 1), (2, 2)])
        self.assertEqual(find_all("a*", ""), [(0, 0)])
        self.assertEqual(find_all("a*?", "ab"), [(0, 0), (1, 1), (2, 2)])
        self.assertEqual(find_all(r"\d+", "a12b345c"), [(1, 3), (4, 7)])

    def test_nullable_quantified_items_terminate_and_fullmatch(self):
        for pat, txt, should_match in [
            ("(a*)*", "", True),
            ("(a*)*", "aaaa", True),
            ("(a*)*", "aaab", False),
            ("(|a)+", "", True),
            ("(|a)+", "aaa", True),
            ("(|a)+", "aab", False),
            ("(()*)*", "", True),
            ("(()*)*", "a", False),
            ("(a?)*b", "aaab", True),
            ("(a?)*b", "aaaa", False),
        ]:
            with self.subTest(pat=pat, txt=txt):
                m = fullmatch(pat, txt)
                self.assertEqual(m is not None, should_match)
                # search must also terminate promptly
                search(pat, txt)

    def test_matches_python_re_on_random_patterns(self):
        rng = random.Random(777)
        atoms = ["a", "b", "c", ".", "[ab]", "[^a]", r"\d", "ab", "ba"]

        def gen(d=0):
            k = rng.choice(["atom", "seq", "alt", "grp", "rep"] if d < 2 else ["atom", "seq"])
            if k == "atom":
                return rng.choice(atoms)
            if k == "seq":
                return "".join(gen(d + 1) for _ in range(rng.randint(1, 3)))
            if k == "alt":
                return "|".join(gen(d + 1) for _ in range(2))
            if k == "grp":
                return "(" + gen(d + 1) + ")"
            inner = rng.choice(atoms + ["(a|b)", "(a|ab)", "(?:ab|b)"])
            q = rng.choice(["*", "+", "?", "*?", "+?", "??", "{0,2}", "{1,2}?", "{2}"])
            return inner + q

        for _ in range(80):
            pat = gen()
            py_p = re.compile(_to_py_re(pat), re.ASCII)
            rx_p = rex_compile(pat)
            self.assertEqual(rx_p.group_count, py_p.groups)
            for _ in range(5):
                txt = "".join(rng.choice("abc\n1") for _ in range(rng.randint(0, 10)))
                m1, m2 = py_p.search(txt), rx_p.search(txt)
                self.assertEqual(m1 is None, m2 is None, f"search {pat!r} on {txt!r}")
                if m1:
                    self.assertEqual(m2.span(), m1.span())
                    self.assertEqual(m2.groups(), m1.groups())
                f1, f2 = py_p.fullmatch(txt), rx_p.fullmatch(txt)
                self.assertEqual(f1 is None, f2 is None, f"fullmatch {pat!r} on {txt!r}")
                if f1:
                    self.assertEqual(f2.span(), f1.span())
                    self.assertEqual(f2.groups(), f1.groups())


class TestRexRobustnessAndSpeed(unittest.TestCase):
    def test_2000_nested_groups_no_recursion_error(self):
        pat = "(" * 2000 + "a" + ")" * 2000
        p = rex_compile(pat)
        self.assertEqual(p.group_count, 2000)
        m = p.search("xxayy")
        self.assertIsNotNone(m)
        self.assertEqual(m.span(), (2, 3))
        self.assertEqual(m.group(1), "a")
        self.assertEqual(m.group(2000), "a")
        self.assertEqual(len(m.groups()), 2000)

    def test_100k_character_text_no_recursion_error(self):
        txt = "a" * 100_000 + "z"
        m = search("a+z", txt)
        self.assertIsNotNone(m)
        self.assertEqual(m.span(), (0, 100_001))
        self.assertIsNone(search("xyz", "a" * 100_000))

    def test_speed_case_1_nested_plus_end(self):
        t0 = time.perf_counter()
        self.assertIsNone(search("(a+)+$", "a" * 20_000 + "b"))
        self.assertLess(time.perf_counter() - t0, 2.0)

    def test_speed_case_2_ambiguous_alt_plus_end(self):
        t0 = time.perf_counter()
        self.assertIsNone(search("(a|aa)+$", "a" * 20_000 + "b"))
        self.assertLess(time.perf_counter() - t0, 2.0)

    def test_speed_case_3_unanchored_x_plus_y(self):
        t0 = time.perf_counter()
        self.assertIsNone(search("(x+x+)+y", "x" * 20_000))
        self.assertLess(time.perf_counter() - t0, 2.0)

    def test_speed_case_4_dotstar_chain(self):
        t0 = time.perf_counter()
        self.assertIsNone(search(".*.*.*z", "a" * 20_000))
        self.assertLess(time.perf_counter() - t0, 2.0)

    def test_speed_case_5_fullmatch_nested_star(self):
        t0 = time.perf_counter()
        self.assertIsNone(fullmatch("(a*)*b", "a" * 20_000))
        self.assertLess(time.perf_counter() - t0, 2.0)

    def test_speed_matching_at_end_20k(self):
        t0 = time.perf_counter()
        m = search("(x+x+)+y", "x" * 20_000 + "y")
        dt = time.perf_counter() - t0
        self.assertEqual(m.span(), (0, 20_001))
        self.assertLess(dt, 2.0)

    def test_speed_find_all_20k(self):
        t0 = time.perf_counter()
        self.assertEqual(find_all("(x+x+)+y", "x" * 20_000), [])
        self.assertLess(time.perf_counter() - t0, 5.0)


class TestRexCLI(unittest.TestCase):
    def _run_cli(self, *args):
        rex_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rex.py")
        return subprocess.run(
            [sys.executable, rex_path, *args],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_cli_match_exit_0(self):
        proc = self._run_cli("a+b", "xaab")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "1 4")
        self.assertEqual(proc.stderr, "")

    def test_cli_no_match_exit_1(self):
        proc = self._run_cli("xyz", "abcdef")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stdout.strip(), "no match")
        self.assertEqual(proc.stderr, "")

    def test_cli_invalid_pattern_exit_2(self):
        proc = self._run_cli("[z-a]", "abc")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertTrue(proc.stderr.startswith("error: "))


if __name__ == "__main__":
    unittest.main()
