"""rex: linear-time regular expression engine built from scratch."""

import string
import sys

__all__ = [
    "RexError",
    "Pattern",
    "Match",
    "compile",
    "search",
    "fullmatch",
    "find_all",
]


class RexError(Exception):
    """Raised for invalid regular expression patterns."""


# NFA bytecode opcodes
_OP_CHAR = 0
_OP_DOT = 1
_OP_ANY = 2
_OP_IN_SET = 3
_OP_NOT_IN_SET = 4
_OP_CLASS_GEN = 5
_OP_SPLIT = 6
_OP_JMP = 7
_OP_SAVE = 8
_OP_ANCHOR_START = 9
_OP_ANCHOR_END = 10
_OP_MATCH = 11

# Consuming opcodes are 0..5
_MAX_CONSUME_OP = 5

_ASCII_PUNCT = frozenset(string.punctuation)
_DIGITS = frozenset("0123456789")
_WORD_CHARS = frozenset(
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_"
)
_SPACE_CHARS = frozenset(" \t\n\r\f\v")

_CONTROL_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "f": "\f",
    "v": "\v",
}

_CLASS_ESCAPES = {
    "d": (_OP_IN_SET, _DIGITS),
    "w": (_OP_IN_SET, _WORD_CHARS),
    "s": (_OP_IN_SET, _SPACE_CHARS),
    "D": (_OP_NOT_IN_SET, _DIGITS),
    "W": (_OP_NOT_IN_SET, _WORD_CHARS),
    "S": (_OP_NOT_IN_SET, _SPACE_CHARS),
}

_MAX_REPEAT = 1000
_DFA_STATE_LIMIT = 2048
_DFA_MIN_LEN = 64


def _is_ascii_digit(ch):
    return "0" <= ch <= "9"


def _parse_escape_atom(pattern, i):
    """Parse an escape starting at backslash index `i`. Return (ast_node, next_i)."""
    n = len(pattern)
    if i + 1 >= n:
        raise RexError("trailing backslash")
    ch = pattern[i + 1]
    if ch in _CLASS_ESCAPES:
        op, charset = _CLASS_ESCAPES[ch]
        return (op, charset), i + 2
    if ch in _CONTROL_ESCAPES:
        return ("CHAR", _CONTROL_ESCAPES[ch]), i + 2
    if ch in _ASCII_PUNCT:
        return ("CHAR", ch), i + 2
    if ch.isalnum():
        raise RexError(f"invalid escape '\\{ch}'")
    return ("CHAR", ch), i + 2


def _parse_class(pattern, i):
    """Parse a character class starting at '[' index `i`. Return (ast_node, next_i)."""
    n = len(pattern)
    i += 1  # skip '['
    if i >= n:
        raise RexError("unterminated character class")

    negated = False
    if pattern[i] == "^":
        negated = True
        i += 1
        if i >= n:
            raise RexError("unterminated character class")

    if pattern[i] == "]":
        raise RexError("empty character class")

    items = []
    closed = False
    while i < n:
        ch = pattern[i]
        if ch == "]":
            i += 1
            closed = True
            break
        if ch == "\\":
            if i + 1 >= n:
                raise RexError("trailing backslash inside character class")
            esc = pattern[i + 1]
            if esc in _CLASS_ESCAPES:
                items.append(("ESC_CLASS", esc))
            elif esc in _CONTROL_ESCAPES:
                items.append(("CHAR", _CONTROL_ESCAPES[esc]))
            elif esc in _ASCII_PUNCT:
                items.append(("CHAR", esc))
            elif esc.isalnum():
                raise RexError(f"invalid escape '\\{esc}' in character class")
            else:
                items.append(("CHAR", esc))
            i += 2
        elif ch == "-":
            items.append(("DASH", "-"))
            i += 1
        else:
            items.append(("CHAR", ch))
            i += 1

    if not closed:
        raise RexError("unterminated character class")

    ascii_bits = bytearray(128)
    non_ascii_all = False
    non_ascii_chars = set()
    non_ascii_ranges = []

    def add_char(c):
        o = ord(c)
        if o < 128:
            ascii_bits[o] = 1
        else:
            non_ascii_chars.add(c)

    def add_range(lo, hi):
        if lo < 128:
            hi_ascii = 127 if hi >= 128 else hi
            for code in range(lo, hi_ascii + 1):
                ascii_bits[code] = 1
        if hi >= 128:
            lo_na = 128 if lo < 128 else lo
            if hi - lo_na <= 256:
                for code in range(lo_na, hi + 1):
                    non_ascii_chars.add(chr(code))
            else:
                non_ascii_ranges.append((lo_na, hi))

    def add_esc_class(code):
        nonlocal non_ascii_all
        if code == "d":
            for c in _DIGITS:
                ascii_bits[ord(c)] = 1
        elif code == "w":
            for c in _WORD_CHARS:
                ascii_bits[ord(c)] = 1
        elif code == "s":
            for c in _SPACE_CHARS:
                ascii_bits[ord(c)] = 1
        elif code == "D":
            for o in range(128):
                if chr(o) not in _DIGITS:
                    ascii_bits[o] = 1
            non_ascii_all = True
        elif code == "W":
            for o in range(128):
                if chr(o) not in _WORD_CHARS:
                    ascii_bits[o] = 1
            non_ascii_all = True
        elif code == "S":
            for o in range(128):
                if chr(o) not in _SPACE_CHARS:
                    ascii_bits[o] = 1
            non_ascii_all = True

    idx = 0
    m = len(items)
    while idx < m:
        if idx + 2 < m and items[idx + 1][0] == "DASH":
            left_kind, left_val = items[idx]
            right_kind, right_val = items[idx + 2]
            if left_kind == "ESC_CLASS" or right_kind == "ESC_CLASS":
                raise RexError("character class escape cannot be a range endpoint")
            lo = ord(left_val)
            hi = ord(right_val)
            if lo > hi:
                raise RexError(f"reversed character range '{left_val}-{right_val}'")
            add_range(lo, hi)
            idx += 3
        else:
            kind, val = items[idx]
            if kind == "ESC_CLASS":
                add_esc_class(val)
            else:
                add_char(val)
            idx += 1

    if negated:
        for o in range(128):
            ascii_bits[o] ^= 1
        if non_ascii_all:
            na_default = False
            na_chars = frozenset()
            na_ranges = ()
        else:
            na_default = True
            na_chars = frozenset(non_ascii_chars)
            na_ranges = tuple(non_ascii_ranges)
    else:
        if non_ascii_all:
            na_default = True
            na_chars = frozenset()
            na_ranges = ()
        else:
            na_default = False
            na_chars = frozenset(non_ascii_chars)
            na_ranges = tuple(non_ascii_ranges)

    if not na_chars and not na_ranges:
        if not na_default:
            included = frozenset(chr(o) for o in range(128) if ascii_bits[o])
            return (_OP_IN_SET, included), i
        excluded = frozenset(chr(o) for o in range(128) if not ascii_bits[o])
        return (_OP_NOT_IN_SET, excluded), i

    ascii_set = frozenset(chr(o) for o in range(128) if ascii_bits[o])
    return (_OP_CLASS_GEN, (ascii_set, na_default, na_chars, na_ranges)), i


def _parse_counted_repeat(pattern, i):
    """Parse {n}, {n,}, or {n,m} starting at '{' index `i`. Return (min_r, max_r, next_i)."""
    n = len(pattern)
    j = i + 1
    if j >= n or not _is_ascii_digit(pattern[j]):
        raise RexError("invalid counted repeat")

    start1 = j
    while j < n and _is_ascii_digit(pattern[j]):
        j += 1
    min_r = int(pattern[start1:j])
    if min_r > _MAX_REPEAT:
        raise RexError(f"repeat count {min_r} exceeds maximum {_MAX_REPEAT}")

    if j >= n:
        raise RexError("unclosed counted repeat")

    if pattern[j] == "}":
        return min_r, min_r, j + 1

    if pattern[j] != ",":
        raise RexError("invalid counted repeat")

    j += 1
    if j >= n:
        raise RexError("unclosed counted repeat")

    if pattern[j] == "}":
        return min_r, None, j + 1

    if not _is_ascii_digit(pattern[j]):
        raise RexError("invalid counted repeat")

    start2 = j
    while j < n and _is_ascii_digit(pattern[j]):
        j += 1
    if j >= n or pattern[j] != "}":
        raise RexError("invalid counted repeat")

    max_r = int(pattern[start2:j])
    if max_r > _MAX_REPEAT:
        raise RexError(f"repeat count {max_r} exceeds maximum {_MAX_REPEAT}")
    if min_r > max_r:
        raise RexError(f"repeat min {min_r} greater than max {max_r}")

    return min_r, max_r, j + 1


def _finish_seq(seq):
    if not seq:
        return ("EMPTY",)
    if len(seq) == 1:
        return seq[0]
    return ("SEQ", seq)


def _finish_alts(alts, seq):
    alts.append(_finish_seq(seq))
    if len(alts) == 1:
        return alts[0]
    return ("ALT", alts)


def _parse(pattern):
    """Iteratively parse `pattern` into (ast, group_count)."""
    n = len(pattern)
    frames = [(None, [], [])]  # (group_id, alts, seq)
    group_count = 0
    i = 0

    while i < n:
        ch = pattern[i]
        if ch == "(":
            if i + 1 < n and pattern[i + 1] == "?":
                if i + 2 < n and pattern[i + 2] == ":":
                    frames.append((None, [], []))
                    i += 3
                else:
                    raise RexError("unsupported group extension '(?'")
            else:
                group_count += 1
                frames.append((group_count, [], []))
                i += 1
            continue

        if ch == ")":
            if len(frames) == 1:
                raise RexError("unmatched ')'")
            gid, alts, seq = frames.pop()
            body = _finish_alts(alts, seq)
            atom = ("GROUP", gid, body) if gid is not None else body
            i += 1
        elif ch == "|":
            gid, alts, seq = frames[-1]
            alts.append(_finish_seq(seq))
            frames[-1] = (gid, alts, [])
            i += 1
            continue
        elif ch in ("*", "+", "?"):
            raise RexError(f"nothing to repeat before '{ch}'")
        elif ch == "{":
            raise RexError("unexpected '{' with nothing to repeat")
        elif ch == "}":
            raise RexError("unexpected '}'")
        elif ch == "^":
            atom = ("ANCHOR_START",)
            i += 1
        elif ch == "$":
            atom = ("ANCHOR_END",)
            i += 1
        elif ch == ".":
            atom = ("DOT",)
            i += 1
        elif ch == "[":
            atom, i = _parse_class(pattern, i)
        elif ch == "\\":
            atom, i = _parse_escape_atom(pattern, i)
        else:
            atom = ("CHAR", ch)
            i += 1

        # Optional single quantifier after atom
        if i < n and pattern[i] in ("*", "+", "?", "{"):
            if atom[0] in ("ANCHOR_START", "ANCHOR_END"):
                raise RexError("cannot quantify anchor")
            qch = pattern[i]
            if qch == "*":
                min_r, max_r = 0, None
                i += 1
            elif qch == "+":
                min_r, max_r = 1, None
                i += 1
            elif qch == "?":
                min_r, max_r = 0, 1
                i += 1
            else:
                min_r, max_r, i = _parse_counted_repeat(pattern, i)

            lazy = False
            if i < n and pattern[i] == "?":
                lazy = True
                i += 1
            atom = ("REPEAT", atom, min_r, max_r, lazy)

        frames[-1][2].append(atom)

    if len(frames) > 1:
        raise RexError("unclosed '('")

    _, alts, seq = frames[0]
    return _finish_alts(alts, seq), group_count


def _compile_ast(ast):
    """Iteratively compile AST to NFA bytecode arrays (ops, arg1, arg2)."""
    # Layout:
    # 0: SPLIT(3, 1)    unanchored search entry
    # 1: ANY            consume any char (including '\n')
    # 2: JMP(0)
    # 3: SAVE(0)        match start (fullmatch entry)
    # ... pattern bytecode ...
    # K: SAVE(1)        match end
    # K+1: MATCH
    ops = [_OP_SPLIT, _OP_ANY, _OP_JMP, _OP_SAVE]
    arg1 = [3, 0, 0, 0]
    arg2 = [1, 0, 0, 0]

    def emit(op, a1=0, a2=0):
        idx = len(ops)
        ops.append(op)
        arg1.append(a1)
        arg2.append(a2)
        return idx

    # Work stack holds tagged commands executed LIFO
    work = [("EMIT", ast)]

    while work:
        task = work.pop()
        tag = task[0]

        if tag == "EMIT":
            node = task[1]
            kind = node[0]

            if kind == "EMPTY":
                pass
            elif kind == "CHAR":
                emit(_OP_CHAR, node[1])
            elif kind == "DOT":
                emit(_OP_DOT)
            elif kind == _OP_IN_SET:
                emit(_OP_IN_SET, node[1])
            elif kind == _OP_NOT_IN_SET:
                emit(_OP_NOT_IN_SET, node[1])
            elif kind == _OP_CLASS_GEN:
                emit(_OP_CLASS_GEN, node[1])
            elif kind == "ANCHOR_START":
                emit(_OP_ANCHOR_START)
            elif kind == "ANCHOR_END":
                emit(_OP_ANCHOR_END)
            elif kind == "SEQ":
                items = node[1]
                for idx in range(len(items) - 1, -1, -1):
                    work.append(("EMIT", items[idx]))
            elif kind == "GROUP":
                gid = node[1]
                body = node[2]
                emit(_OP_SAVE, 2 * gid)
                work.append(("RAW", _OP_SAVE, 2 * gid + 1, 0))
                work.append(("EMIT", body))
            elif kind == "ALT":
                alts = node[1]
                end_jmps = []
                work.append(("PATCH_JMPS", end_jmps))
                work.append(("EMIT", alts[-1]))
                for idx in range(len(alts) - 2, -1, -1):
                    holder = [0]
                    work.append(("ALT_END", holder, end_jmps))
                    work.append(("EMIT", alts[idx]))
                    work.append(("ALT_SPLIT", holder))
            elif kind == "REPEAT":
                _, body, min_r, max_r, lazy = node
                if max_r is None:
                    if min_r == 0:
                        # body* or body*?
                        holder = [0]
                        work.append(("STAR_END", holder, lazy))
                        work.append(("EMIT", body))
                        work.append(("STAR_START", holder, lazy))
                    else:
                        # (min_r - 1) mandatory copies + body+ / body+?
                        holder = [0]
                        work.append(("PLUS_END", holder, lazy))
                        work.append(("EMIT", body))
                        work.append(("PLUS_MARK", holder))
                        for _ in range(min_r - 1):
                            work.append(("EMIT", body))
                else:
                    opt = max_r - min_r
                    if opt > 0:
                        opt_splits = []
                        work.append(("PATCH_OPT", opt_splits, lazy))
                        for _ in range(opt):
                            work.append(("EMIT", body))
                            work.append(("OPT_SPLIT", opt_splits, lazy))
                    for _ in range(min_r):
                        work.append(("EMIT", body))

        elif tag == "RAW":
            emit(task[1], task[2], task[3])

        elif tag == "ALT_SPLIT":
            holder = task[1]
            s = emit(_OP_SPLIT, len(ops) + 1, -1)
            holder[0] = s

        elif tag == "ALT_END":
            holder, end_jmps = task[1], task[2]
            j = emit(_OP_JMP, -1)
            end_jmps.append(j)
            arg2[holder[0]] = len(ops)

        elif tag == "PATCH_JMPS":
            target = len(ops)
            for j in task[1]:
                arg1[j] = target

        elif tag == "STAR_START":
            holder, lazy = task[1], task[2]
            if lazy:
                s = emit(_OP_SPLIT, -1, len(ops) + 1)
            else:
                s = emit(_OP_SPLIT, len(ops) + 1, -1)
            holder[0] = s

        elif tag == "STAR_END":
            holder, lazy = task[1], task[2]
            s = holder[0]
            emit(_OP_JMP, s)
            if lazy:
                arg1[s] = len(ops)
            else:
                arg2[s] = len(ops)

        elif tag == "PLUS_MARK":
            task[1][0] = len(ops)

        elif tag == "PLUS_END":
            start = task[1][0]
            lazy = task[2]
            after = len(ops) + 1
            if lazy:
                emit(_OP_SPLIT, after, start)
            else:
                emit(_OP_SPLIT, start, after)

        elif tag == "OPT_SPLIT":
            opt_splits, lazy = task[1], task[2]
            if lazy:
                s = emit(_OP_SPLIT, -1, len(ops) + 1)
            else:
                s = emit(_OP_SPLIT, len(ops) + 1, -1)
            opt_splits.append(s)

        elif tag == "PATCH_OPT":
            opt_splits, lazy = task[1], task[2]
            after = len(ops)
            if lazy:
                for s in opt_splits:
                    arg1[s] = after
            else:
                for s in opt_splits:
                    arg2[s] = after

    emit(_OP_SAVE, 1)
    emit(_OP_MATCH)
    return tuple(ops), tuple(arg1), tuple(arg2)


def _match_class_gen(ch, spec):
    ascii_set, na_default, na_chars, na_ranges = spec
    o = ord(ch)
    if o < 128:
        return ch in ascii_set
    in_na = ch in na_chars
    if not in_na and na_ranges:
        for lo, hi in na_ranges:
            if lo <= o <= hi:
                in_na = True
                break
    return (not in_na) if na_default else in_na


class Match:
    """Result of a regular expression match."""

    __slots__ = ("_text", "_group_count", "_slots")

    def __init__(self, text, group_count, slots):
        self._text = text
        self._group_count = group_count
        self._slots = slots

    def span(self):
        return (self._slots[0], self._slots[1])

    def group(self, n=0):
        if isinstance(n, bool) or not isinstance(n, int):
            raise IndexError("group index must be an integer")
        if n < 0 or n > self._group_count:
            raise IndexError("no such group")
        s = self._slots[2 * n]
        if s < 0:
            return None
        e = self._slots[2 * n + 1]
        return self._text[s:e]

    def groups(self):
        text = self._text
        slots = self._slots
        res = []
        for g in range(1, self._group_count + 1):
            s = slots[2 * g]
            if s < 0:
                res.append(None)
            else:
                res.append(text[s:slots[2 * g + 1]])
        return tuple(res)

    def __repr__(self):
        s, e = self._slots[0], self._slots[1]
        return f"<Match span=({s}, {e}), match={self._text[s:e]!r}>"


class Pattern:
    """Compiled regular expression pattern."""

    def __init__(self, pattern, ops, arg1, arg2, group_count):
        self.pattern = pattern
        self.group_count = group_count
        self._ops = ops
        self._arg1 = arg1
        self._arg2 = arg2
        self._num_states = len(ops)
        self._match_pc = len(ops) - 1
        self._match_bit = 1 << self._match_pc
        # Lazy DFA transition caches (state_mask -> {ch: next_mask})
        self._dfa_mid = {}
        self._dfa_mid_size = 0
        # Precomputed epsilon closures for single states under (at_start, at_end)
        self._eps_cache = {}

    def _eps_closure_mask(self, init_mask, at_start, at_end):
        """Compute epsilon-closure bitmask of NFA states (keeping consuming + MATCH states)."""
        ops = self._ops
        arg1 = self._arg1
        arg2 = self._arg2

        seen = init_mask
        out = 0
        stack = []
        m = init_mask
        while m:
            lsb = m & -m
            stack.append(lsb.bit_length() - 1)
            m ^= lsb

        while stack:
            pc = stack.pop()
            op = ops[pc]
            if op <= _MAX_CONSUME_OP or op == _OP_MATCH:
                out |= 1 << pc
            elif op == _OP_SPLIT:
                t1 = arg1[pc]
                b1 = 1 << t1
                if not (seen & b1):
                    seen |= b1
                    stack.append(t1)
                t2 = arg2[pc]
                b2 = 1 << t2
                if not (seen & b2):
                    seen |= b2
                    stack.append(t2)
            elif op == _OP_JMP:
                t = arg1[pc]
                b = 1 << t
                if not (seen & b):
                    seen |= b
                    stack.append(t)
            elif op == _OP_SAVE:
                t = pc + 1
                b = 1 << t
                if not (seen & b):
                    seen |= b
                    stack.append(t)
            elif op == _OP_ANCHOR_START:
                if at_start:
                    t = pc + 1
                    b = 1 << t
                    if not (seen & b):
                        seen |= b
                        stack.append(t)
            elif op == _OP_ANCHOR_END:
                if at_end:
                    t = pc + 1
                    b = 1 << t
                    if not (seen & b):
                        seen |= b
                        stack.append(t)
        return out

    def _dfa_step(self, state_mask, ch, at_end):
        """Advance NFA bitmask by consuming `ch`, then epsilon-closure."""
        ops = self._ops
        arg1 = self._arg1
        next_raw = 0
        m = state_mask
        while m:
            lsb = m & -m
            pc = lsb.bit_length() - 1
            m ^= lsb
            op = ops[pc]
            if op == _OP_CHAR:
                if ch == arg1[pc]:
                    next_raw |= 1 << (pc + 1)
            elif op == _OP_DOT:
                if ch != "\n":
                    next_raw |= 1 << (pc + 1)
            elif op == _OP_ANY:
                next_raw |= 1 << (pc + 1)
            elif op == _OP_IN_SET:
                if ch in arg1[pc]:
                    next_raw |= 1 << (pc + 1)
            elif op == _OP_NOT_IN_SET:
                if ch not in arg1[pc]:
                    next_raw |= 1 << (pc + 1)
            elif op == _OP_CLASS_GEN:
                if _match_class_gen(ch, arg1[pc]):
                    next_raw |= 1 << (pc + 1)
        if not next_raw:
            return 0
        return self._eps_closure_mask(next_raw, False, at_end)

    def _dfa_exists(self, text, start_pos, fullmatch):
        """Fast Lazy DFA existence check. Returns True, False, or None if state cache exceeded."""
        n = len(text)
        entry = 3 if fullmatch else 0
        match_bit = self._match_bit

        if start_pos == n:
            s = self._eps_closure_mask(1 << entry, start_pos == 0, True)
            return bool(s & match_bit)

        s = self._eps_closure_mask(1 << entry, start_pos == 0, False)
        if not s:
            return False
        if not fullmatch and (s & match_bit):
            return True

        dfa_mid = self._dfa_mid
        end_idx = n - 1
        i = start_pos
        while i < end_idx:
            ch = text[i]
            row = dfa_mid.get(s)
            if row is not None:
                ns = row.get(ch)
                if ns is None:
                    ns = self._dfa_step(s, ch, False)
                    row[ch] = ns
            else:
                if self._dfa_mid_size >= _DFA_STATE_LIMIT:
                    return None
                ns = self._dfa_step(s, ch, False)
                dfa_mid[s] = {ch: ns}
                self._dfa_mid_size += 1
            s = ns
            if not s:
                return False
            if not fullmatch and (s & match_bit):
                return True
            i += 1

        # Final character i == n - 1 -> transitions into position n (at_end=True)
        s = self._dfa_step(s, text[end_idx], True)
        return bool(s & match_bit)

    def _run_pikevm_span_only(self, text, start_pos, fullmatch):
        """Fast PikeVM tracking only (start_pos, end_pos) without group slots."""
        ops = self._ops
        arg1 = self._arg1
        arg2 = self._arg2
        n = len(text)
        entry = 3 if fullmatch else 0

        visited = [0] * self._num_states
        gen = 0
        clist = [(entry, -1)]
        best_span = None
        stack = []

        for i in range(start_pos, n + 1):
            gen += 1
            nlist = []
            ch = text[i] if i < n else None
            at_start = i == 0
            at_end = i == n

            for init_pc, init_start in clist:
                stack.append((init_pc, init_start))
                matched_here = False
                while stack:
                    pc, st = stack.pop()
                    if visited[pc] == gen:
                        continue
                    visited[pc] = gen
                    op = ops[pc]

                    if op <= _MAX_CONSUME_OP:
                        if ch is not None:
                            if op == _OP_CHAR:
                                if ch == arg1[pc]:
                                    nlist.append((pc + 1, st))
                            elif op == _OP_DOT:
                                if ch != "\n":
                                    nlist.append((pc + 1, st))
                            elif op == _OP_ANY:
                                nlist.append((pc + 1, st))
                            elif op == _OP_IN_SET:
                                if ch in arg1[pc]:
                                    nlist.append((pc + 1, st))
                            elif op == _OP_NOT_IN_SET:
                                if ch not in arg1[pc]:
                                    nlist.append((pc + 1, st))
                            elif op == _OP_CLASS_GEN:
                                if _match_class_gen(ch, arg1[pc]):
                                    nlist.append((pc + 1, st))
                    elif op == _OP_SPLIT:
                        stack.append((arg2[pc], st))
                        stack.append((arg1[pc], st))
                    elif op == _OP_JMP:
                        stack.append((arg1[pc], st))
                    elif op == _OP_SAVE:
                        slot = arg1[pc]
                        if slot == 0:
                            stack.append((pc + 1, i))
                        else:
                            stack.append((pc + 1, st))
                    elif op == _OP_ANCHOR_START:
                        if at_start:
                            stack.append((pc + 1, st))
                    elif op == _OP_ANCHOR_END:
                        if at_end:
                            stack.append((pc + 1, st))
                    elif op == _OP_MATCH:
                        if not fullmatch or at_end:
                            best_span = (st, i)
                            stack.clear()
                            matched_here = True
                            break
                if matched_here:
                    break

            clist = nlist
            if not clist:
                break

        return best_span

    def _run_pikevm_captures(self, text, start_pos, fullmatch):
        """Exact PikeVM with persistent O(1) linked-chain capture slots."""
        ops = self._ops
        arg1 = self._arg1
        arg2 = self._arg2
        n = len(text)
        entry = 3 if fullmatch else 0

        visited = [0] * self._num_states
        gen = 0
        clist = [(entry, None)]
        best_caps = None
        found = False
        stack = []

        for i in range(start_pos, n + 1):
            gen += 1
            nlist = []
            ch = text[i] if i < n else None
            at_start = i == 0
            at_end = i == n

            for init_pc, init_caps in clist:
                stack.append((init_pc, init_caps))
                matched_here = False
                while stack:
                    pc, caps = stack.pop()
                    if visited[pc] == gen:
                        continue
                    visited[pc] = gen
                    op = ops[pc]

                    if op <= _MAX_CONSUME_OP:
                        if ch is not None:
                            if op == _OP_CHAR:
                                if ch == arg1[pc]:
                                    nlist.append((pc + 1, caps))
                            elif op == _OP_DOT:
                                if ch != "\n":
                                    nlist.append((pc + 1, caps))
                            elif op == _OP_ANY:
                                nlist.append((pc + 1, caps))
                            elif op == _OP_IN_SET:
                                if ch in arg1[pc]:
                                    nlist.append((pc + 1, caps))
                            elif op == _OP_NOT_IN_SET:
                                if ch not in arg1[pc]:
                                    nlist.append((pc + 1, caps))
                            elif op == _OP_CLASS_GEN:
                                if _match_class_gen(ch, arg1[pc]):
                                    nlist.append((pc + 1, caps))
                    elif op == _OP_SPLIT:
                        stack.append((arg2[pc], caps))
                        stack.append((arg1[pc], caps))
                    elif op == _OP_JMP:
                        stack.append((arg1[pc], caps))
                    elif op == _OP_SAVE:
                        stack.append((pc + 1, (caps, arg1[pc], i)))
                    elif op == _OP_ANCHOR_START:
                        if at_start:
                            stack.append((pc + 1, caps))
                    elif op == _OP_ANCHOR_END:
                        if at_end:
                            stack.append((pc + 1, caps))
                    elif op == _OP_MATCH:
                        if not fullmatch or at_end:
                            best_caps = caps
                            found = True
                            stack.clear()
                            matched_here = True
                            break
                if matched_here:
                    break

            clist = nlist
            if not clist:
                break

        if not found:
            return None

        slots = [-1] * (2 * (self.group_count + 1))
        cur = best_caps
        while cur is not None:
            prev, slot, pos = cur
            if slots[slot] == -1:
                slots[slot] = pos
            cur = prev
        return Match(text, self.group_count, slots)

    def _search_span(self, text, start_pos):
        if len(text) - start_pos >= _DFA_MIN_LEN:
            exists = self._dfa_exists(text, start_pos, False)
            if exists is False:
                return None
        return self._run_pikevm_span_only(text, start_pos, False)

    def search(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        if len(text) >= _DFA_MIN_LEN:
            exists = self._dfa_exists(text, 0, False)
            if exists is False:
                return None
        if self.group_count == 0:
            span = self._run_pikevm_span_only(text, 0, False)
            if span is None:
                return None
            return Match(text, 0, [span[0], span[1]])
        return self._run_pikevm_captures(text, 0, False)

    def fullmatch(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        if len(text) >= _DFA_MIN_LEN:
            exists = self._dfa_exists(text, 0, True)
            if exists is False:
                return None
            if exists is True and self.group_count == 0:
                return Match(text, 0, [0, len(text)])
        if self.group_count == 0:
            span = self._run_pikevm_span_only(text, 0, True)
            if span is None:
                return None
            return Match(text, 0, [span[0], span[1]])
        return self._run_pikevm_captures(text, 0, True)

    def find_all(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        n = len(text)
        spans = []
        pos = 0
        while pos <= n:
            span = self._search_span(text, pos)
            if span is None:
                break
            spans.append(span)
            s, e = span
            pos = e + 1 if e == s else e
        return spans


def compile(pattern):
    if not isinstance(pattern, str):
        raise TypeError("pattern must be a str")
    ast, group_count = _parse(pattern)
    ops, arg1, arg2 = _compile_ast(ast)
    return Pattern(pattern, ops, arg1, arg2, group_count)


def search(pattern, text):
    return compile(pattern).search(text)


def fullmatch(pattern, text):
    return compile(pattern).fullmatch(text)


def find_all(pattern, text):
    return compile(pattern).find_all(text)


def _main(argv):
    if len(argv) != 3:
        sys.stderr.write("error: expected PATTERN and TEXT arguments\n")
        return 2
    pattern, text = argv[1], argv[2]
    try:
        m = search(pattern, text)
    except RexError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    if m is None:
        sys.stdout.write("no match\n")
        return 1
    s, e = m.span()
    sys.stdout.write(f"{s} {e}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv))
