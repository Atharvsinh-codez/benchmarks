"""A small regular-expression engine.

Backtracking follows the same priorities as Python's ``re`` (leftmost start,
greedy before shorter, lazy before longer, left alternative before right).
Failed (instruction, text position) pairs are remembered, so a pattern cannot
take exponential time by retrying the same state.
"""

import sys


class RexError(Exception):
    """Raised when a pattern is not valid."""


class Match:
    """One successful match. Group 0 is the whole match."""

    def __init__(self, text, start, end, groups, group_count):
        self._text = text
        self._start = start
        self._end = end
        self._groups = groups
        self._group_count = group_count

    def span(self):
        return (self._start, self._end)

    def group(self, n=0):
        if isinstance(n, bool) or not isinstance(n, int):
            raise IndexError("group index out of range")
        if n < 0 or n > self._group_count:
            raise IndexError("group index out of range")
        if n == 0:
            return self._text[self._start : self._end]
        slot = self._groups[n - 1]
        if slot is None:
            return None
        return self._text[slot[0] : slot[1]]

    def groups(self):
        return tuple(self.group(i) for i in range(1, self._group_count + 1))


class Pattern:
    """A compiled pattern. ``group_count`` is the number of capturing groups."""

    def __init__(self, code, full_code, group_count, loops):
        self._code = code
        self._full_code = full_code
        self.group_count = group_count
        self._loops = loops

    def search(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        found = _search_at(self._code, text, self.group_count, self._loops)
        if found is None:
            return None
        start, end, groups = found
        return Match(text, start, end, groups, self.group_count)

    def fullmatch(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        found = _search_at(self._full_code, text, self.group_count, self._loops, anchored=True)
        if found is None:
            return None
        start, end, groups = found
        return Match(text, start, end, groups, self.group_count)

    def find_all(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        spans = []
        pos = 0
        n = len(text)
        memo = {}
        while pos <= n:
            found = _search_at(
                self._code,
                text,
                self.group_count,
                self._loops,
                min_start=pos,
                memo=memo,
            )
            if found is None:
                break
            start, end, _groups = found
            spans.append((start, end))
            if start == end:
                pos = end + 1
            else:
                pos = end
        return spans


def compile(pattern):
    """Compile ``pattern`` into a :class:`Pattern`."""
    if not isinstance(pattern, str):
        raise TypeError("pattern must be a str")
    ast, group_count = _parse(pattern)
    code, loops = _compile_tree(ast, wrap_search=True)
    full_code, full_loops = _compile_tree(("cat", [("bol",), ast, ("eol",)]))
    return Pattern(code, full_code, group_count, max(loops, full_loops))


def search(pattern, text):
    """Compile ``pattern`` and search ``text`` for the leftmost match."""
    return compile(pattern).search(text)


def fullmatch(pattern, text):
    """Compile ``pattern`` and match it against the whole text."""
    return compile(pattern).fullmatch(text)


def find_all(pattern, text):
    """Compile ``pattern`` and return every non-overlapping match span."""
    return compile(pattern).find_all(text)


# --- parsing -----------------------------------------------------------------

_PUNCT = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
_SIMPLE = {"n": "\n", "t": "\t", "r": "\r", "f": "\f", "v": "\v"}


def _parse(pattern):
    group_count = 0
    frames = [{"alts": [[]]}]
    i = 0
    n = len(pattern)

    def atoms():
        return frames[-1]["alts"][-1]

    while i < n:
        ch = pattern[i]
        if ch == "\\":
            node, i = _parse_escape(pattern, i, in_class=False)
            atoms().append(node)
        elif ch == ".":
            atoms().append(("dot",))
            i += 1
        elif ch == "^":
            atoms().append(("bol",))
            i += 1
        elif ch == "$":
            atoms().append(("eol",))
            i += 1
        elif ch == "[":
            node, i = _parse_class(pattern, i)
            atoms().append(node)
        elif ch == "|":
            frames[-1]["alts"].append([])
            i += 1
        elif ch == "(":
            if i + 1 < n and pattern[i + 1] == "?":
                if i + 2 < n and pattern[i + 2] == ":":
                    frames.append({"alts": [[]], "capturing": False, "gid": None})
                    i += 3
                else:
                    raise RexError("invalid (? group")
            else:
                group_count += 1
                frames.append({"alts": [[]], "capturing": True, "gid": group_count})
                i += 1
        elif ch == ")":
            if len(frames) == 1:
                raise RexError("unbalanced parenthesis")
            frame = frames.pop()
            node = _finish_frame(frame)
            atoms().append(node)
            i += 1
        elif ch in "*+?{":
            node, i = _parse_quantifier(pattern, i, atoms())
            atoms().append(node)
        elif ch == "}":
            raise RexError("unescaped }")
        else:
            atoms().append(("lit", ch))
            i += 1
    if len(frames) != 1:
        raise RexError("unbalanced parenthesis")
    return _finish_frame(frames[0]), group_count


def _finish_frame(frame):
    branches = []
    for alt in frame["alts"]:
        if not alt:
            branches.append(("empty",))
        elif len(alt) == 1:
            branches.append(alt[0])
        else:
            branches.append(("cat", tuple(alt)))
    if len(branches) == 1:
        node = branches[0]
    else:
        node = ("alt", tuple(branches))
    if frame.get("capturing"):
        node = ("group", frame["gid"], node)
    return node


def _parse_quantifier(pattern, i, current):
    if not current:
        raise RexError("nothing to repeat")
    last = current.pop()
    if last[0] in ("bol", "eol"):
        raise RexError("quantifier on anchor")
    if last[0] == "repeat":
        raise RexError("stacked quantifier")
    ch = pattern[i]
    if ch == "*":
        mn, mx = 0, None
        i += 1
    elif ch == "+":
        mn, mx = 1, None
        i += 1
    elif ch == "?":
        mn, mx = 0, 1
        i += 1
    else:
        mn, mx, i = _parse_brace(pattern, i)
    greedy = True
    if i < len(pattern) and pattern[i] == "?":
        greedy = False
        i += 1
    return ("repeat", last, mn, mx, greedy), i


def _parse_brace(pattern, i):
    # pattern[i] == "{"
    j = i + 1
    n = len(pattern)
    if j >= n or not ("0" <= pattern[j] <= "9"):
        raise RexError("invalid quantifier")
    while j < n and "0" <= pattern[j] <= "9":
        j += 1
    low = int(pattern[i + 1 : j])
    if j >= n:
        raise RexError("invalid quantifier")
    if pattern[j] == "}":
        if low > 1000:
            raise RexError("count above 1000")
        return low, low, j + 1
    if pattern[j] != ",":
        raise RexError("invalid quantifier")
    j += 1
    if j < n and pattern[j] == "}":
        if low > 1000:
            raise RexError("count above 1000")
        return low, None, j + 1
    if j >= n or not ("0" <= pattern[j] <= "9"):
        raise RexError("invalid quantifier")
    k = j
    while k < n and "0" <= pattern[k] <= "9":
        k += 1
    if k >= n or pattern[k] != "}":
        raise RexError("invalid quantifier")
    high = int(pattern[j:k])
    if low > 1000 or high > 1000 or low > high:
        raise RexError("invalid quantifier")
    return low, high, k + 1


def _parse_escape(pattern, i, in_class):
    if i + 1 >= len(pattern):
        raise RexError("trailing backslash")
    c = pattern[i + 1]
    if c in _SIMPLE:
        return ("lit", _SIMPLE[c]), i + 2
    if c in "dDwWsS":
        if in_class:
            return ("cat", c), i + 2
        return ("cclass", _class_from_escape(c)), i + 2
    if c in _PUNCT:
        return ("lit", c), i + 2
    raise RexError("bad escape \\" + c)


def _class_from_escape(c):
    cs = _CharSet(False)
    _add_category(cs, c)
    return cs


def _parse_class(pattern, i):
    i += 1
    n = len(pattern)
    if i >= n:
        raise RexError("unclosed character class")
    negated = False
    if pattern[i] == "^":
        negated = True
        i += 1
    tokens = []
    while i < n and pattern[i] != "]":
        if pattern[i] == "\\":
            tok, i = _parse_escape(pattern, i, in_class=True)
            tokens.append(tok)
        else:
            tokens.append(("lit", pattern[i]))
            i += 1
    if i >= n or pattern[i] != "]":
        raise RexError("unclosed character class")
    i += 1
    if not tokens:
        raise RexError("empty character class")
    cs = _CharSet(negated)
    pending = None
    k = 0
    nt = len(tokens)
    while k < nt:
        tok = tokens[k]
        is_last = k == nt - 1
        if tok == ("lit", "-") and pending is not None and not is_last:
            right = tokens[k + 1]
            left = pending
            pending = None
            if left[0] != "lit" or right[0] != "lit":
                raise RexError("invalid range")
            a = ord(left[1])
            b = ord(right[1])
            if a > b:
                raise RexError("reversed range")
            for code in range(a, b + 1):
                cs.chars.add(chr(code))
            k += 2
            continue
        if pending is not None:
            _add_token(cs, pending)
        pending = tok
        k += 1
    if pending is not None:
        _add_token(cs, pending)
    return ("cclass", cs), i


def _add_token(cs, tok):
    if tok[0] == "lit":
        cs.chars.add(tok[1])
    elif tok[0] == "cat":
        _add_category(cs, tok[1])
    else:
        raise RexError("invalid character class")


def _add_category(cs, c):
    if c == "d":
        cs.pos |= 1
    elif c == "w":
        cs.pos |= 2
    elif c == "s":
        cs.pos |= 4
    elif c == "D":
        cs.neg |= 1
    elif c == "W":
        cs.neg |= 2
    elif c == "S":
        cs.neg |= 4


class _CharSet:
    __slots__ = ("negated", "chars", "pos", "neg")

    def __init__(self, negated):
        self.negated = negated
        self.chars = set()
        self.pos = 0
        self.neg = 0

    def matches(self, ch):
        inn = False
        if ch in self.chars:
            inn = True
        elif self.pos or self.neg:
            digit = "0" <= ch <= "9"
            word = digit or ch == "_" or "A" <= ch <= "Z" or "a" <= ch <= "z"
            space = ch in " \t\n\r\f\v"
            pos = self.pos
            neg = self.neg
            if (pos & 1 and digit) or (pos & 2 and word) or (pos & 4 and space):
                inn = True
            elif (neg & 1 and not digit) or (neg & 2 and not word) or (neg & 4 and not space):
                inn = True
        if self.negated:
            return not inn
        return inn


# --- compiler ----------------------------------------------------------------

_OP_CHAR = 0
_OP_DOT = 1
_OP_CLASS = 2
_OP_BOL = 3
_OP_EOL = 4
_OP_SAVE = 5
_OP_JUMP = 6
_OP_SPLIT = 7
_OP_MATCH = 8
_OP_MARK = 9
_OP_BEGIN = 10
_OP_ANY = 11


def _compile_tree(node, wrap_search=False):
    code = []
    loops = [0]

    def emit(op):
        code.append(op)
        return len(code) - 1

    def walk(cur):
        kind = cur[0]
        if kind == "lit":
            emit((_OP_CHAR, cur[1]))
        elif kind == "dot":
            emit((_OP_DOT,))
        elif kind == "cclass":
            emit((_OP_CLASS, cur[1]))
        elif kind == "bol":
            emit((_OP_BOL,))
        elif kind == "eol":
            emit((_OP_EOL,))
        elif kind == "empty":
            return
        elif kind == "cat":
            for part in cur[1]:
                walk(part)
        elif kind == "alt":
            _compile_alt(cur[1], walk, emit, code)
        elif kind == "group":
            gid = cur[1]
            emit((_OP_SAVE, gid, 0))
            walk(cur[2])
            emit((_OP_SAVE, gid, 1))
        elif kind == "repeat":
            _compile_repeat(cur[1], cur[2], cur[3], cur[4], walk, emit, code, loops)
        else:
            raise RexError("internal compile error")

    old_limit = sys.getrecursionlimit()
    if old_limit < 8000:
        sys.setrecursionlimit(8000)
    try:
        if wrap_search:
            # Try the pattern at the current index, otherwise skip one character.
            # One run covers every start position, so failure memory is shared.
            split_at = emit((_OP_SPLIT, 0, 0))
            begin_at = len(code)
            emit((_OP_BEGIN,))
            walk(node)
            emit((_OP_MATCH,))
            advance_at = len(code)
            emit((_OP_ANY,))
            emit((_OP_JUMP, split_at))
            code[split_at] = (_OP_SPLIT, begin_at, advance_at)
        else:
            emit((_OP_BEGIN,))
            walk(node)
            emit((_OP_MATCH,))
    except RecursionError:
        raise RexError("pattern is too deeply nested") from None
    finally:
        if sys.getrecursionlimit() != old_limit:
            sys.setrecursionlimit(old_limit)
    return tuple(code), loops[0]


def _compile_alt(branches, walk, emit, code):
    jumps = []
    last = len(branches) - 1
    for i, branch in enumerate(branches):
        split_at = None
        if i != last:
            split_at = emit((_OP_SPLIT, 0, 0))
        start = len(code)
        walk(branch)
        if split_at is not None:
            jump_at = emit((_OP_JUMP, 0))
            jumps.append(jump_at)
            code[split_at] = (_OP_SPLIT, start, len(code))
    end = len(code)
    for jump_at in jumps:
        code[jump_at] = (_OP_JUMP, end)


def _compile_repeat(body, mn, mx, greedy, walk, emit, code, loops):
    for _ in range(mn):
        walk(body)
    if mx == mn:
        return
    if mx is None:
        _compile_star(body, greedy, walk, emit, code, loops)
        return
    splits = []
    for _ in range(mx - mn):
        split_at = emit((_OP_SPLIT, 0, 0))
        body_at = len(code)
        walk(body)
        splits.append((split_at, body_at))
    end = len(code)
    for split_at, body_at in splits:
        if greedy:
            code[split_at] = (_OP_SPLIT, body_at, end)
        else:
            code[split_at] = (_OP_SPLIT, end, body_at)


def _compile_star(body, greedy, walk, emit, code, loops):
    loop_id = loops[0]
    loops[0] = loop_id + 1
    split_at = emit((_OP_SPLIT, 0, 0))
    body_at = len(code)
    emit((_OP_MARK, loop_id))
    walk(body)
    emit((_OP_JUMP, split_at))
    after = len(code)
    if greedy:
        code[split_at] = (_OP_SPLIT, body_at, after)
    else:
        code[split_at] = (_OP_SPLIT, after, body_at)


# --- matcher -----------------------------------------------------------------

def _search_at(code, text, group_count, loops, anchored=False, min_start=0, memo=None):
    if memo is None:
        memo = {}
    groups = [None] * group_count
    found = _exec(code, text, min_start, groups, loops, memo)
    if found is None:
        return None
    start, end = found
    if anchored and (start != 0 or end != len(text)):
        return None
    frozen = tuple(None if g is None else (g[0], g[1]) for g in groups)
    return start, end, frozen


def _exec(code, text, start, groups, loops, memo):
    """Run ``code`` at ``start``. Return ``(match_start, end)``, or None.

    ``memo`` stores failing (pc, sp) pairs. A repeat that does not advance
    the text is cut off so empty loops cannot spin.
    """
    n = len(text)
    progress = [-1] * loops
    # Heap stack of frames: (pc, sp, stage, snap_g, snap_p)
    # stage 0 = enter, 1 = first child returned, 2 = second child returned.
    stack = [(0, start, 0, None, None)]
    child_ok = False
    match_start = start
    end_pos = start
    code_get = code.__getitem__
    while stack:
        pc, sp, stage, snap_g, snap_p = stack[-1]
        if stage == 0:
            key = (pc, sp)
            if key in memo:
                child_ok = False
                stack.pop()
                continue
            op = code_get(pc)
            kind = op[0]
            if kind == _OP_MATCH:
                end_pos = sp
                stack.pop()
                child_ok = True
                continue
            if kind == _OP_BEGIN:
                match_start = sp
                stack[-1] = (pc, sp, 1, None, None)
                stack.append((pc + 1, sp, 0, None, None))
                continue
            if kind == _OP_ANY:
                if sp < n:
                    stack[-1] = (pc, sp, 1, None, None)
                    stack.append((pc + 1, sp + 1, 0, None, None))
                else:
                    memo[key] = True
                    stack.pop()
                    child_ok = False
                continue
            if kind == _OP_CHAR:
                if sp < n and text[sp] == op[1]:
                    stack[-1] = (pc, sp, 1, None, None)
                    stack.append((pc + 1, sp + 1, 0, None, None))
                else:
                    memo[key] = True
                    stack.pop()
                    child_ok = False
                continue
            if kind == _OP_DOT:
                if sp < n and text[sp] != "\n":
                    stack[-1] = (pc, sp, 1, None, None)
                    stack.append((pc + 1, sp + 1, 0, None, None))
                else:
                    memo[key] = True
                    stack.pop()
                    child_ok = False
                continue
            if kind == _OP_CLASS:
                if sp < n and op[1].matches(text[sp]):
                    stack[-1] = (pc, sp, 1, None, None)
                    stack.append((pc + 1, sp + 1, 0, None, None))
                else:
                    memo[key] = True
                    stack.pop()
                    child_ok = False
                continue
            if kind == _OP_BOL:
                if sp == 0:
                    stack[-1] = (pc, sp, 1, None, None)
                    stack.append((pc + 1, sp, 0, None, None))
                else:
                    memo[key] = True
                    stack.pop()
                    child_ok = False
                continue
            if kind == _OP_EOL:
                if sp == n:
                    stack[-1] = (pc, sp, 1, None, None)
                    stack.append((pc + 1, sp, 0, None, None))
                else:
                    memo[key] = True
                    stack.pop()
                    child_ok = False
                continue
            if kind == _OP_SAVE:
                idx = op[1] - 1
                slot = groups[idx]
                if slot is None:
                    groups[idx] = [sp, sp]
                else:
                    groups[idx][op[2]] = sp
                stack[-1] = (pc, sp, 1, None, None)
                stack.append((pc + 1, sp, 0, None, None))
                continue
            if kind == _OP_JUMP:
                stack[-1] = (pc, sp, 1, None, None)
                stack.append((op[1], sp, 0, None, None))
                continue
            if kind == _OP_MARK:
                lid = op[1]
                if progress[lid] == sp:
                    # Empty iteration. Do not memoize: progress is part of the state.
                    stack.pop()
                    child_ok = False
                else:
                    progress[lid] = sp
                    stack[-1] = (pc, sp, 1, None, None)
                    stack.append((pc + 1, sp, 0, None, None))
                continue
            if kind == _OP_SPLIT:
                if groups:
                    snap = tuple(None if g is None else (g[0], g[1]) for g in groups)
                else:
                    snap = ()
                stack[-1] = (pc, sp, 1, snap, progress[:])
                stack.append((op[1], sp, 0, None, None))
                continue
            raise RexError("internal matcher error")
        if stage == 1:
            op = code_get(pc)
            kind = op[0]
            key = (pc, sp)
            if kind == _OP_SPLIT and not child_ok:
                _restore(groups, snap_g)
                progress = snap_p
                stack[-1] = (pc, sp, 2, snap_g, snap_p)
                stack.append((op[2], sp, 0, None, None))
                continue
            if not child_ok and kind != _OP_MARK:
                # MARK failures depend on the repeat cursor, so they are not cached.
                memo[key] = True
            stack.pop()
            continue
        # stage 2: second alternative of a split finished
        key = (pc, sp)
        if not child_ok:
            memo[key] = True
        stack.pop()
    if child_ok:
        return match_start, end_pos
    return None


def _restore(groups, snap):
    for i, saved in enumerate(snap):
        if saved is None:
            groups[i] = None
        else:
            groups[i] = [saved[0], saved[1]]


def main(argv):
    if len(argv) != 3:
        print("error: expected PATTERN TEXT", file=sys.stderr)
        return 2
    pattern = argv[1]
    text = argv[2]
    try:
        found = search(pattern, text)
    except RexError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if found is None:
        print("no match")
        return 1
    start, end = found.span()
    print(f"{start} {end}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
