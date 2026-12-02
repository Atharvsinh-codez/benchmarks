"""Regular expression engine with leftmost-first backtracking semantics.

The matcher is a memoized bytecode interpreter. Memoizing each (instruction,
text position) pair keeps hard patterns polynomial, including nested
quantifiers such as (a+)+.
"""

import sys


class RexError(Exception):
    """Raised when a pattern is syntactically invalid."""


class Match:
    """One successful match. Group 0 is the whole match."""

    __slots__ = ("_text", "_spans", "_group_count")

    def __init__(self, text, spans, group_count):
        self._text = text
        self._spans = spans
        self._group_count = group_count

    def span(self):
        return self._spans[0]

    def group(self, n=0):
        if type(n) is not int or n < 0 or n > self._group_count:
            raise IndexError("group index out of range")
        start, end = self._spans[n]
        if start is None or end is None:
            return None
        return self._text[start:end]

    def groups(self):
        return tuple(self.group(i) for i in range(1, self._group_count + 1))


class Pattern:
    """A compiled pattern. `group_count` is the number of capturing groups."""

    __slots__ = ("group_count", "_code", "_full_code")

    def __init__(self, group_count, code, full_code):
        self.group_count = group_count
        self._code = code
        self._full_code = full_code

    def search(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        return _search(self._code, text, self.group_count, scan=True)

    def fullmatch(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        return _search(self._full_code, text, self.group_count, scan=False)

    def find_all(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        return _find_all(self._code, text, self.group_count)


def compile(pattern):
    """Compile `pattern` into a Pattern. Raises RexError or TypeError."""
    if not isinstance(pattern, str):
        raise TypeError("pattern must be a str")
    group_count, code, full_code = _compile(pattern)
    return Pattern(group_count, code, full_code)


def search(pattern, text):
    return compile(pattern).search(text)


def fullmatch(pattern, text):
    return compile(pattern).fullmatch(text)


def find_all(pattern, text):
    return compile(pattern).find_all(text)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

_CLASS_ESCAPES = {
    "d": "d",
    "D": "D",
    "w": "w",
    "W": "W",
    "s": "s",
    "S": "S",
}
_CHAR_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "f": "\f",
    "v": "\v",
}


def _is_ascii_alnum(ch):
    return ("0" <= ch <= "9") or ("A" <= ch <= "Z") or ("a" <= ch <= "z")


def _escape_char(pattern, index):
    """Return (kind, value, new_index). kind is 'char' or 'class'."""
    if index >= len(pattern):
        raise RexError("trailing backslash")
    ch = pattern[index]
    if ch in _CLASS_ESCAPES:
        return "class", _CLASS_ESCAPES[ch], index + 1
    if ch in _CHAR_ESCAPES:
        return "char", _CHAR_ESCAPES[ch], index + 1
    if _is_ascii_alnum(ch):
        raise RexError("unknown escape \\" + ch)
    # Punctuation, whitespace and other non-alphanumerics are literal.
    return "char", ch, index + 1


def _parse(pattern):
    """Iterative parser. Returns (group_count, ast)."""
    length = len(pattern)
    index = 0
    # Each frame: [list of alts, current alt(list), capturing index or None]
    frames = [[[], [], None]]
    group_count = 0

    def current_alt():
        return frames[-1][1]

    def finish_frame(frame):
        alts, alt, capturing = frame
        alts.append(alt)
        node = ("alt", alts) if len(alts) != 1 else ("cat", alt)
        if len(alts) == 1:
            node = ("cat", alt)
        else:
            node = ("alt", [("cat", item) for item in alts])
        if capturing is None:
            return node
        return ("cap", capturing, node)

    while index < length:
        ch = pattern[index]
        if ch == "\\":
            kind, value, index = _escape_char(pattern, index + 1)
            if kind == "class":
                current_alt().append(("cls", False, (("k", value),)))
            else:
                current_alt().append(("char", value))
            continue
        if ch == ".":
            current_alt().append(("any",))
            index += 1
            continue
        if ch == "^":
            current_alt().append(("bol",))
            index += 1
            continue
        if ch == "$":
            current_alt().append(("eol",))
            index += 1
            continue
        if ch == "|":
            frame = frames[-1]
            frame[0].append(frame[1])
            frame[1] = []
            index += 1
            continue
        if ch == "(":
            index += 1
            capturing = None
            if index < length and pattern[index] == "?":
                index += 1
                if index >= length or pattern[index] != ":":
                    raise RexError("unknown group (?")
                index += 1
            else:
                group_count += 1
                capturing = group_count
            frames.append([[], [], capturing])
            continue
        if ch == ")":
            if len(frames) == 1:
                raise RexError("unbalanced parenthesis")
            node = finish_frame(frames.pop())
            current_alt().append(node)
            index += 1
            continue
        if ch == "[":
            node, index = _parse_class(pattern, index)
            current_alt().append(node)
            continue
        if ch in "*+?{":
            _attach_quantifier(pattern, index, current_alt())
            index = _quantifier_end
            continue
        if ch == "}":
            raise RexError("unescaped }")
        current_alt().append(("char", ch))
        index += 1

    if len(frames) != 1:
        raise RexError("unbalanced parenthesis")
    ast = finish_frame(frames[0])
    return group_count, ast


_quantifier_end = 0


def _attach_quantifier(pattern, index, alt):
    global _quantifier_end
    if not alt:
        raise RexError("quantifier with nothing to repeat")
    atom = alt[-1]
    if atom[0] in ("rep", "bol", "eol"):
        raise RexError("quantifier with nothing to repeat")
    ch = pattern[index]
    lazy = False
    if ch == "*":
        minimum, maximum = 0, None
        index += 1
    elif ch == "+":
        minimum, maximum = 1, None
        index += 1
    elif ch == "?":
        minimum, maximum = 0, 1
        index += 1
    else:
        minimum, maximum, index = _parse_brace(pattern, index)
    if index < len(pattern) and pattern[index] == "?":
        lazy = True
        index += 1
    alt[-1] = ("rep", atom, minimum, maximum, lazy)
    _quantifier_end = index


def _parse_brace(pattern, index):
    """Parse {n}, {n,} or {n,m} starting at `{`."""
    length = len(pattern)
    if index >= length or pattern[index] != "{":
        raise RexError("invalid quantifier")
    cursor = index + 1
    if cursor >= length or not pattern[cursor].isdigit():
        raise RexError("invalid quantifier")
    start_digits = cursor
    while cursor < length and pattern[cursor].isdigit():
        cursor += 1
    minimum = int(pattern[start_digits:cursor])
    maximum = minimum
    if cursor < length and pattern[cursor] == ",":
        cursor += 1
        if cursor < length and pattern[cursor].isdigit():
            end_digits = cursor
            while cursor < length and pattern[cursor].isdigit():
                cursor += 1
            maximum = int(pattern[end_digits:cursor])
        else:
            maximum = None
    if cursor >= length or pattern[cursor] != "}":
        raise RexError("invalid quantifier")
    if minimum > 1000 or (maximum is not None and maximum > 1000):
        raise RexError("quantifier above 1000")
    if maximum is not None and maximum < minimum:
        raise RexError("quantifier range is reversed")
    return minimum, maximum, cursor + 1


def _parse_class(pattern, index):
    """Parse a character class starting at `[`. Returns (node, new_index)."""
    length = len(pattern)
    index += 1
    if index >= length:
        raise RexError("unclosed character class")
    negated = False
    if pattern[index] == "^":
        negated = True
        index += 1
        if index >= length:
            raise RexError("unclosed character class")
    atoms = []
    closed = False
    while index < length:
        if pattern[index] == "]":
            closed = True
            index += 1
            break
        atom, index = _parse_class_atom(pattern, index)
        if (
            index < length
            and pattern[index] == "-"
            and index + 1 < length
            and pattern[index + 1] != "]"
        ):
            index += 1
            atom2, index = _parse_class_atom(pattern, index)
            if atom[0] != "c" or atom2[0] != "c":
                raise RexError("invalid range endpoint")
            if atom[1] > atom2[1]:
                raise RexError("reversed range")
            atoms.append(("range", atom[1], atom2[1]))
        else:
            atoms.append(atom)
    if not closed:
        raise RexError("unclosed character class")
    if not atoms:
        raise RexError("empty character class")
    return ("cls", negated, tuple(atoms)), index


def _parse_class_atom(pattern, index):
    if index >= len(pattern):
        raise RexError("unclosed character class")
    ch = pattern[index]
    if ch == "\\":
        kind, value, index = _escape_char(pattern, index + 1)
        if kind == "class":
            return ("k", value), index
        return ("c", value), index
    return ("c", ch), index + 1


# ---------------------------------------------------------------------------
# Compiler
# ---------------------------------------------------------------------------

def _compile(pattern):
    group_count, ast = _parse(pattern)
    code = _emit(ast, anchor_end=False)
    full_code = _emit(ast, anchor_end=True)
    return group_count, code, full_code


def _emit(ast, anchor_end):
    """Compile without Python recursion so deep groups cannot overflow."""
    code = []

    def emit(op):
        code.append(op)
        return len(code) - 1

    tasks = [("expr", ast)]
    while tasks:
        task = tasks.pop()
        kind = task[0]
        if kind == "expr":
            expr = task[1]
            tag = expr[0]
            if tag == "cat":
                for part in reversed(expr[1]):
                    tasks.append(("expr", part))
            elif tag == "char":
                emit(("char", expr[1]))
            elif tag == "any":
                emit(("any",))
            elif tag == "bol":
                emit(("bol",))
            elif tag == "eol":
                emit(("eol",))
            elif tag == "cls":
                emit(("class", _class_matcher(expr[1], expr[2])))
            elif tag == "cap":
                emit(("save", expr[1] * 2))
                tasks.append(("save", expr[1] * 2 + 1))
                tasks.append(("expr", expr[2]))
            elif tag == "alt":
                tasks.append(("alt", expr[1], 0, [], None))
            elif tag == "rep":
                _schedule_rep(tasks, expr[1], expr[2], expr[3], expr[4])
            else:
                raise RexError("internal compile error")
        elif kind == "save":
            emit(("save", task[1]))
        elif kind == "alt":
            arms, index, jumps, split_at = task[1], task[2], task[3], task[4]
            if split_at is not None:
                jumps.append(emit(("jmp", 0)))
                code[split_at] = ("split", split_at + 1, len(code))
            if index == len(arms):
                end = len(code)
                for jump_at in jumps:
                    code[jump_at] = ("jmp", end)
                continue
            new_split = None
            if index != len(arms) - 1:
                new_split = emit(("split", 0, 0))
            tasks.append(("alt", arms, index + 1, jumps, new_split))
            tasks.append(("expr", arms[index]))
        elif kind == "star":
            body, lazy = task[1], task[2]
            split_at = emit(("split", 0, 0))
            tasks.append(("star_end", split_at, len(code), lazy))
            tasks.append(("expr", body))
        elif kind == "star_end":
            split_at, body_at, lazy = task[1], task[2], task[3]
            emit(("jmp", split_at))
            after = len(code)
            if lazy:
                code[split_at] = ("split", after, body_at)
            else:
                code[split_at] = ("split", body_at, after)
        elif kind == "opt":
            body, lazy = task[1], task[2]
            split_at = emit(("split", 0, 0))
            tasks.append(("opt_end", split_at, len(code), lazy))
            tasks.append(("expr", body))
        elif kind == "opt_end":
            split_at, body_at, lazy = task[1], task[2], task[3]
            after = len(code)
            if lazy:
                code[split_at] = ("split", after, body_at)
            else:
                code[split_at] = ("split", body_at, after)
        else:
            raise RexError("internal compile error")

    body = code[:]
    code.clear()
    emit(("save", 0))
    code.extend(body)
    if anchor_end:
        emit(("eol",))
    emit(("save", 1))
    emit(("match",))
    _shift_jumps(code, 1)
    return tuple(code)


def _schedule_rep(tasks, body, minimum, maximum, lazy):
    if maximum == 0:
        return
    actions = [("expr", body) for _ in range(minimum)]
    if maximum is None:
        actions.append(("star", body, lazy))
    else:
        actions.extend(("opt", body, lazy) for _ in range(maximum - minimum))
    for action in reversed(actions):
        tasks.append(action)


def _shift_jumps(code, delta):
    """Move every absolute jump by `delta` after prepending an instruction."""
    for index, op in enumerate(code):
        if op[0] == "split":
            code[index] = ("split", op[1] + delta, op[2] + delta)
        elif op[0] == "jmp":
            code[index] = ("jmp", op[1] + delta)


def _kind_match(kind, ch):
    if kind == "d":
        return "0" <= ch <= "9"
    if kind == "D":
        return not ("0" <= ch <= "9")
    if kind == "w":
        return (
            "0" <= ch <= "9"
            or "A" <= ch <= "Z"
            or "a" <= ch <= "z"
            or ch == "_"
        )
    if kind == "W":
        return not (
            "0" <= ch <= "9"
            or "A" <= ch <= "Z"
            or "a" <= ch <= "z"
            or ch == "_"
        )
    if kind == "s":
        return ch in " \t\n\r\f\v"
    if kind == "S":
        return ch not in " \t\n\r\f\v"
    return False


def _class_matcher(negated, atoms):
    ascii_map = bytearray(128)
    extras = set()
    ranges = []
    kinds = []

    def add_char(ch):
        code = ord(ch)
        if code < 128:
            ascii_map[code] = 1
        else:
            extras.add(ch)

    for atom in atoms:
        tag = atom[0]
        if tag == "c":
            add_char(atom[1])
        elif tag == "range":
            start, end = atom[1], atom[2]
            if ord(end) < 128:
                code = ord(start)
                last = ord(end)
                while code <= last:
                    ascii_map[code] = 1
                    code += 1
            elif ord(start) >= 128 and ord(end) - ord(start) <= 2048:
                code = ord(start)
                last = ord(end)
                while code <= last:
                    extras.add(chr(code))
                    code += 1
            else:
                ranges.append((start, end))
        else:
            kinds.append(atom[1])

    has_ranges = bool(ranges)
    has_kinds = bool(kinds)
    has_extras = bool(extras)

    def matcher(ch):
        code = ord(ch)
        found = False
        if code < 128:
            found = ascii_map[code] == 1
        elif has_extras and ch in extras:
            found = True
        if not found and has_ranges:
            for start, end in ranges:
                if start <= ch <= end:
                    found = True
                    break
        if not found and has_kinds:
            for kind in kinds:
                if _kind_match(kind, ch):
                    found = True
                    break
        if negated:
            return not found
        return found

    return matcher


# ---------------------------------------------------------------------------
# Memoized backtracking VM
# ---------------------------------------------------------------------------

_MISSING = object()


def _exec(code, text, start, slots, memo):
    """Match `code` at `start`. Return a slot tuple, or None."""
    length = len(text)
    active = set()
    stack = [[0, start, slots, 0]]
    returned = _MISSING
    code_len = len(code)

    while stack:
        frame = stack[-1]
        pc = frame[0]
        sp = frame[1]
        groups = frame[2]
        stage = frame[3]

        if stage != 0:
            result = returned
            returned = _MISSING
            op = code[pc]
            kind = op[0]
            if kind == "split" and stage == 3 and result is None:
                frame[3] = 4
                stack.append([op[2], sp, groups, 0])
                continue
            key = (pc, sp)
            if result is None:
                memo[key] = None
            else:
                memo[key] = (result[0], _diff(groups, result[1]))
            active.discard(key)
            stack.pop()
            returned = result
            continue

        key = (pc, sp)
        cached = memo.get(key, _MISSING)
        if cached is not _MISSING:
            stack.pop()
            if cached is None:
                returned = None
            else:
                returned = (cached[0], _apply(groups, cached[1]))
            continue
        if key in active:
            stack.pop()
            returned = None
            continue
        if pc >= code_len:
            active.discard(key)
            stack.pop()
            returned = None
            continue

        active.add(key)
        op = code[pc]
        kind = op[0]

        if kind == "char":
            if sp < length and text[sp] == op[1]:
                frame[3] = 2
                stack.append([pc + 1, sp + 1, groups, 0])
            else:
                active.discard(key)
                memo[key] = None
                stack.pop()
                returned = None
        elif kind == "any":
            if sp < length and text[sp] != "\n":
                frame[3] = 2
                stack.append([pc + 1, sp + 1, groups, 0])
            else:
                active.discard(key)
                memo[key] = None
                stack.pop()
                returned = None
        elif kind == "class":
            if sp < length and op[1](text[sp]):
                frame[3] = 2
                stack.append([pc + 1, sp + 1, groups, 0])
            else:
                active.discard(key)
                memo[key] = None
                stack.pop()
                returned = None
        elif kind == "bol":
            if sp == 0:
                frame[3] = 2
                stack.append([pc + 1, sp, groups, 0])
            else:
                active.discard(key)
                memo[key] = None
                stack.pop()
                returned = None
        elif kind == "eol":
            if sp == length:
                frame[3] = 2
                stack.append([pc + 1, sp, groups, 0])
            else:
                active.discard(key)
                memo[key] = None
                stack.pop()
                returned = None
        elif kind == "save":
            slot = op[1]
            if groups[slot] == sp:
                updated = groups
            else:
                updated = list(groups)
                updated[slot] = sp
                updated = tuple(updated)
            frame[3] = 2
            stack.append([pc + 1, sp, updated, 0])
        elif kind == "jmp":
            frame[3] = 2
            stack.append([op[1], sp, groups, 0])
        elif kind == "split":
            frame[3] = 3
            stack.append([op[1], sp, groups, 0])
        elif kind == "match":
            active.discard(key)
            memo[key] = (sp, ())
            stack.pop()
            returned = (sp, groups)
        else:
            raise RexError("internal matcher error")

    if returned is _MISSING or returned is None:
        return None
    return returned[1]


def _diff(old, new):
    if old is new:
        return ()
    writes = []
    for index, value in enumerate(new):
        if old[index] != value:
            writes.append((index, value))
    return tuple(writes)


def _apply(groups, writes):
    if not writes:
        return groups
    updated = list(groups)
    for index, value in writes:
        updated[index] = value
    return tuple(updated)


def _slots_to_spans(slots, group_count):
    spans = []
    for index in range(group_count + 1):
        spans.append((slots[index * 2], slots[index * 2 + 1]))
    return spans


def _search(code, text, group_count, scan):
    memo = {}
    width = (group_count + 1) * 2
    blank = (None,) * width
    limit = len(text) + 1
    starts = range(limit) if scan else (0,)
    for start in starts:
        slots = _exec(code, text, start, blank, memo)
        if slots is not None:
            return Match(text, _slots_to_spans(slots, group_count), group_count)
    return None


def _find_all(code, text, group_count):
    memo = {}
    width = (group_count + 1) * 2
    blank = (None,) * width
    length = len(text)
    spans = []
    pos = 0
    while pos <= length:
        slots = _exec(code, text, pos, blank, memo)
        if slots is None:
            pos += 1
            continue
        end = slots[1]
        spans.append((slots[0], end))
        if end is None or end <= pos:
            pos += 1
        else:
            pos = end
    return spans


def main(argv):
    if len(argv) != 3:
        print("error: expected PATTERN and TEXT", file=sys.stderr)
        return 2
    pattern, text = argv[1], argv[2]
    try:
        found = search(pattern, text)
    except RexError as exc:
        print("error: " + str(exc), file=sys.stderr)
        return 2
    if found is None:
        print("no match")
        return 1
    start, end = found.span()
    print(str(start) + " " + str(end))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
