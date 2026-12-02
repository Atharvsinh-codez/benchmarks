"""Small regular-expression engine.

Matching follows Python's re module with ASCII classes and with $ meaning
the very end of the text. Invalid patterns raise RexError.
"""

import string
import sys

_PUNCT = set(string.punctuation)
_IDENT_ESCAPE = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "f": "\f",
    "v": "\v",
}
_CLASS_FLAGS = {"d": 1, "w": 2, "s": 4, "D": 8, "W": 16, "S": 32}
_EMPTY_WRITES = {}


class RexError(Exception):
    """Raised for every invalid pattern."""


class Match:
    def __init__(self, text, start, end, slots):
        self._text = text
        self._start = start
        self._end = end
        self._slots = slots

    def span(self):
        return (self._start, self._end)

    def group(self, n=0):
        if isinstance(n, bool) or not isinstance(n, int):
            raise IndexError("group index out of range")
        slots = self._slots
        if n < 0 or n >= len(slots):
            raise IndexError("group index out of range")
        slot = slots[n]
        if slot is None:
            return None
        return self._text[slot[0]:slot[1]]

    def groups(self):
        return tuple(self.group(i) for i in range(1, len(self._slots)))


class Pattern:
    def __init__(self, code, group_count):
        self.code = code
        self.group_count = group_count
        self._full_code = code[:-1] + [("eol",), ("match",)]

    def search(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        memo = {}
        n = len(text)
        for start in range(n + 1):
            found = _eval(self.code, text, start, memo)
            if found is not None:
                end, writes = found
                return _match(text, start, end, writes, self.group_count)
        return None

    def fullmatch(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        found = _eval(self._full_code, text, 0, {})
        if found is None:
            return None
        end, writes = found
        return _match(text, 0, end, writes, self.group_count)

    def find_all(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a str")
        memo = {}
        n = len(text)
        spans = []
        pos = 0
        code = self.code
        while pos <= n:
            found = _eval(code, text, pos, memo)
            if found is None:
                pos += 1
                continue
            end = found[0]
            spans.append((pos, end))
            pos = end + 1 if end == pos else end
        return spans


def compile(pattern):
    if not isinstance(pattern, str):
        raise TypeError("pattern must be a str")
    limit = sys.getrecursionlimit()
    # Nested groups recurse through several parser frames per level.
    if limit < 50000:
        sys.setrecursionlimit(50000)
    try:
        ast, group_count = _parse(pattern)
        code = _compile_ast(ast)
    finally:
        if sys.getrecursionlimit() != limit:
            sys.setrecursionlimit(limit)
    return Pattern(code, group_count)


def search(pattern, text):
    return compile(pattern).search(text)


def fullmatch(pattern, text):
    return compile(pattern).fullmatch(text)


def find_all(pattern, text):
    return compile(pattern).find_all(text)


def _match(text, start, end, writes, group_count):
    slots = [None] * (group_count + 1)
    slots[0] = (start, end)
    starts = {}
    ends = {}
    for (group, which), at in writes.items():
        if which == 0:
            starts[group] = at
        else:
            ends[group] = at
    for group in range(1, group_count + 1):
        if group in starts and group in ends:
            slots[group] = (starts[group], ends[group])
    return Match(text, start, end, slots)


def _eval(code, text, start_pos, memo):
    n = len(text)
    stack = [[0, start_pos, 0, None]]
    in_progress = set()
    child = None
    while stack:
        frame = stack[-1]
        pc = frame[0]
        pos = frame[1]
        step = frame[2]
        key = (pc, pos)
        op = code[pc]
        kind = op[0]
        if step == 0:
            if key in memo:
                child = memo[key]
                stack.pop()
                continue
            if key in in_progress:
                child = None
                stack.pop()
                continue
            in_progress.add(key)
            if kind == "char":
                if pos < n and text[pos] == op[1]:
                    frame[2] = 1
                    frame[3] = "pass"
                    stack.append([pc + 1, pos + 1, 0, None])
                else:
                    memo[key] = None
                    in_progress.remove(key)
                    child = None
                    stack.pop()
            elif kind == "any":
                if pos < n and text[pos] != "\n":
                    frame[2] = 1
                    frame[3] = "pass"
                    stack.append([pc + 1, pos + 1, 0, None])
                else:
                    memo[key] = None
                    in_progress.remove(key)
                    child = None
                    stack.pop()
            elif kind == "class":
                if pos < n and _class_has(op[1], text[pos]):
                    frame[2] = 1
                    frame[3] = "pass"
                    stack.append([pc + 1, pos + 1, 0, None])
                else:
                    memo[key] = None
                    in_progress.remove(key)
                    child = None
                    stack.pop()
            elif kind == "bol":
                if pos == 0:
                    frame[2] = 1
                    frame[3] = "pass"
                    stack.append([pc + 1, pos, 0, None])
                else:
                    memo[key] = None
                    in_progress.remove(key)
                    child = None
                    stack.pop()
            elif kind == "eol":
                if pos == n:
                    frame[2] = 1
                    frame[3] = "pass"
                    stack.append([pc + 1, pos, 0, None])
                else:
                    memo[key] = None
                    in_progress.remove(key)
                    child = None
                    stack.pop()
            elif kind == "save":
                frame[2] = 1
                frame[3] = "save"
                stack.append([pc + 1, pos, 0, None])
            elif kind == "split":
                frame[2] = 1
                frame[3] = "split"
                stack.append([op[1], pos, 0, None])
            elif kind == "jump":
                frame[2] = 1
                frame[3] = "pass"
                stack.append([op[1], pos, 0, None])
            elif kind == "match":
                child = (pos, _EMPTY_WRITES)
                memo[key] = child
                in_progress.remove(key)
                stack.pop()
            else:
                raise RexError("invalid compiled pattern")
        elif step == 1:
            tag = frame[3]
            if tag == "pass":
                memo[key] = child
                in_progress.remove(key)
                stack.pop()
            elif tag == "save":
                if child is None:
                    memo[key] = None
                    in_progress.remove(key)
                    stack.pop()
                else:
                    end, writes = child
                    slot = (op[1], op[2])
                    if slot in writes:
                        merged = writes
                    else:
                        merged = writes.copy()
                        merged[slot] = pos
                    child = (end, merged)
                    memo[key] = child
                    in_progress.remove(key)
                    stack.pop()
            else:
                if child is not None:
                    memo[key] = child
                    in_progress.remove(key)
                    stack.pop()
                else:
                    frame[2] = 2
                    stack.append([op[2], pos, 0, None])
        else:
            memo[key] = child
            in_progress.remove(key)
            stack.pop()
    return child


def _class_has(spec, ch):
    negated, chars, flags = spec
    ok = ch in chars
    if not ok and flags:
        digit = "0" <= ch <= "9"
        word = digit or ch == "_" or "A" <= ch <= "Z" or "a" <= ch <= "z"
        space = ch in " \t\n\r\f\v"
        if flags & 1 and digit:
            ok = True
        elif flags & 2 and word:
            ok = True
        elif flags & 4 and space:
            ok = True
        elif flags & 8 and not digit:
            ok = True
        elif flags & 16 and not word:
            ok = True
        elif flags & 32 and not space:
            ok = True
    if negated:
        return not ok
    return ok


class _Parser:
    def __init__(self, pattern):
        self.s = pattern
        self.n = len(pattern)
        self.i = 0
        self.groups = 0

    def peek(self):
        if self.i >= self.n:
            return ""
        return self.s[self.i]

    def eat(self):
        ch = self.s[self.i]
        self.i += 1
        return ch

    def parse(self):
        node = self.parse_alt(False)
        if self.i != self.n:
            raise RexError("unbalanced parenthesis")
        return node, self.groups

    def parse_alt(self, in_group):
        options = [self.parse_concat(in_group)]
        while self.peek() == "|":
            self.eat()
            options.append(self.parse_concat(in_group))
        if len(options) == 1:
            return options[0]
        return ("alt", options)

    def parse_concat(self, in_group):
        items = []
        while True:
            ch = self.peek()
            if ch == "" or ch == "|":
                break
            if ch == ")":
                if not in_group:
                    raise RexError("unbalanced parenthesis")
                break
            items.append(self.parse_piece())
        if not items:
            return ("empty",)
        if len(items) == 1:
            return items[0]
        return ("cat", items)

    def parse_piece(self):
        atom = self.parse_atom()
        quant = self.parse_quantifier()
        if quant is None:
            return atom
        if self.peek() in {"*", "+", "?", "{"}:
            raise RexError("quantifier after quantifier")
        if atom[0] in ("bol", "eol"):
            raise RexError("quantifier on anchor")
        lo, hi, lazy = quant
        return ("rep", atom, lo, hi, lazy)

    def parse_atom(self):
        ch = self.peek()
        if ch == "" or ch in ")|":
            raise RexError("nothing to repeat")
        if ch in "*+?":
            raise RexError("nothing to repeat")
        if ch == "{":
            raise RexError("nothing to repeat")
        if ch == "}":
            raise RexError("unescaped }")
        if ch == "(":
            return self.parse_group()
        if ch == "[":
            return ("class", self.parse_class())
        if ch == ".":
            self.eat()
            return ("dot",)
        if ch == "^":
            self.eat()
            return ("bol",)
        if ch == "$":
            self.eat()
            return ("eol",)
        if ch == "\\":
            return self.parse_escape(False)
        self.eat()
        return ("lit", ch)

    def parse_group(self):
        self.eat()
        capturing = True
        index = None
        if self.peek() == "?":
            self.eat()
            if self.peek() != ":":
                raise RexError("invalid group, only (?: is allowed")
            self.eat()
            capturing = False
        if capturing:
            self.groups += 1
            index = self.groups
        inner = self.parse_alt(True)
        if self.peek() != ")":
            raise RexError("unbalanced parenthesis")
        self.eat()
        if not capturing:
            return inner
        return ("cap", index, inner)

    def parse_quantifier(self):
        ch = self.peek()
        if ch == "*":
            self.eat()
            return (0, None, self._lazy())
        if ch == "+":
            self.eat()
            return (1, None, self._lazy())
        if ch == "?":
            self.eat()
            return (0, 1, self._lazy())
        if ch != "{":
            return None
        self.eat()
        lo = self._count()
        if lo is None:
            raise RexError("invalid counted repeat")
        hi = lo
        if self.peek() == ",":
            self.eat()
            if self.peek() == "}":
                hi = None
            else:
                hi = self._count()
                if hi is None:
                    raise RexError("invalid counted repeat")
        if self.peek() != "}":
            raise RexError("invalid counted repeat")
        self.eat()
        if lo > 1000 or (hi is not None and hi > 1000):
            raise RexError("count above 1000")
        if hi is not None and hi < lo:
            raise RexError("invalid counted repeat")
        return (lo, hi, self._lazy())

    def _lazy(self):
        if self.peek() == "?":
            self.eat()
            return True
        return False

    def _count(self):
        start = self.i
        while self.peek().isdigit():
            self.eat()
        if start == self.i:
            return None
        return int(self.s[start:self.i])

    def parse_escape(self, in_class):
        if self.peek() != "\\":
            raise RexError("bad escape")
        self.eat()
        if self.i >= self.n:
            raise RexError("trailing backslash")
        ch = self.eat()
        if ch in _IDENT_ESCAPE:
            return ("lit", _IDENT_ESCAPE[ch]) if not in_class else ("char", _IDENT_ESCAPE[ch])
        if ch in _CLASS_FLAGS:
            spec = (False, frozenset(), _CLASS_FLAGS[ch])
            return ("class", spec) if not in_class else ("set", _CLASS_FLAGS[ch])
        if ch in _PUNCT:
            return ("lit", ch) if not in_class else ("char", ch)
        raise RexError("bad escape")

    def parse_class(self):
        self.eat()
        negated = False
        if self.peek() == "^":
            negated = True
            self.eat()
        chars = set()
        flags = 0
        pending = None
        saw = False

        def commit(token):
            nonlocal flags
            if token[0] == "char":
                chars.add(token[1])
            else:
                flags |= token[1]

        while True:
            if self.i >= self.n:
                raise RexError("unclosed character class")
            if self.peek() == "]":
                self.eat()
                break
            token = self._class_token()
            saw = True
            if (
                self.peek() == "-"
                and self.i + 1 < self.n
                and self.s[self.i + 1] != "]"
            ):
                self.eat()
                if self.i >= self.n:
                    raise RexError("unclosed character class")
                right = self._class_token()
                if token[0] != "char" or right[0] != "char":
                    raise RexError("range endpoint cannot be a class escape")
                if ord(token[1]) > ord(right[1]):
                    raise RexError("reversed range")
                for codepoint in range(ord(token[1]), ord(right[1]) + 1):
                    chars.add(chr(codepoint))
                if pending is not None:
                    commit(pending)
                    pending = None
                continue
            if pending is not None:
                commit(pending)
            if token[0] == "char":
                pending = token
            else:
                pending = None
                commit(token)
        if pending is not None:
            commit(pending)
        if not saw:
            raise RexError("empty character class")
        return (negated, frozenset(chars), flags)

    def _class_token(self):
        if self.peek() == "\\":
            return self.parse_escape(True)
        if self.peek() == "":
            raise RexError("unclosed character class")
        return ("char", self.eat())


def _parse(pattern):
    return _Parser(pattern).parse()


def _compile_ast(node):
    code = []

    def emit(op):
        code.append(op)
        return len(code) - 1

    def compile_node(current):
        kind = current[0]
        if kind == "empty":
            return
        if kind == "lit":
            emit(("char", current[1]))
            return
        if kind == "dot":
            emit(("any",))
            return
        if kind == "class":
            emit(("class", current[1]))
            return
        if kind == "bol":
            emit(("bol",))
            return
        if kind == "eol":
            emit(("eol",))
            return
        if kind == "cat":
            for item in current[1]:
                compile_node(item)
            return
        if kind == "alt":
            jumps = []
            options = current[1]
            for index, option in enumerate(options):
                if index < len(options) - 1:
                    split_at = emit(("split", 0, 0))
                    compile_node(option)
                    jumps.append(emit(("jump", 0)))
                    code[split_at] = ("split", split_at + 1, len(code))
                else:
                    compile_node(option)
            end = len(code)
            for jump_at in jumps:
                code[jump_at] = ("jump", end)
            return
        if kind == "cap":
            group = current[1]
            emit(("save", group, 0))
            compile_node(current[2])
            emit(("save", group, 1))
            return
        if kind == "rep":
            item, lo, hi, lazy = current[1], current[2], current[3], current[4]
            for _ in range(lo):
                compile_node(item)
            if hi is None:
                start = len(code)
                split_at = emit(("split", 0, 0))
                body = len(code)
                compile_node(item)
                emit(("jump", start))
                end = len(code)
                if lazy:
                    code[split_at] = ("split", end, body)
                else:
                    code[split_at] = ("split", body, end)
            elif hi > lo:
                splits = []
                for _ in range(hi - lo):
                    split_at = emit(("split", 0, 0))
                    splits.append(split_at)
                    compile_node(item)
                end = len(code)
                for split_at in splits:
                    body = split_at + 1
                    if lazy:
                        code[split_at] = ("split", end, body)
                    else:
                        code[split_at] = ("split", body, end)
            return
        raise RexError("invalid pattern")

    compile_node(node)
    emit(("match",))
    return code


def main(argv):
    if len(argv) != 3:
        print("error: expected PATTERN and TEXT", file=sys.stderr)
        return 2
    try:
        found = search(argv[1], argv[2])
    except RexError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except TypeError as exc:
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
