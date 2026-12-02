"""A small, ASCII-oriented, prioritized regular expression engine."""

import string
import sys


class RexError(Exception):
    """Invalid regular expression."""


_SPACE = " \t\n\r\f\v"
_SETS = {
    "d": frozenset(string.digits),
    "w": frozenset(string.ascii_letters + string.digits + "_"),
    "s": frozenset(_SPACE),
}
_CONTROLS = {"n": "\n", "t": "\t", "r": "\r", "f": "\f", "v": "\v"}


def _escape(pattern, i):
    if i + 1 >= len(pattern):
        raise RexError("trailing backslash")
    c = pattern[i + 1]
    if c in _SETS:
        return ("set", _SETS[c], False), i + 2
    if c.lower() in _SETS and c.isupper():
        return ("set", _SETS[c.lower()], True), i + 2
    if c in _CONTROLS:
        return ("lit", _CONTROLS[c]), i + 2
    if c in string.punctuation:
        return ("lit", c), i + 2
    raise RexError("unknown escape")


def _class(pattern, i):
    i += 1
    neg = i < len(pattern) and pattern[i] == "^"
    if neg:
        i += 1
    parts = []
    while i < len(pattern) and pattern[i] != "]":
        if pattern[i] == "\\":
            part, i = _escape(pattern, i)
            if part[0] == "lit":
                part = ("esc", part[1])
        else:
            part = ("lit", pattern[i])
            i += 1
        parts.append(part)
    if i == len(pattern):
        raise RexError("unclosed class")
    if not parts:
        raise RexError("empty class")
    chars = set()
    complements = []
    j = 0
    while j < len(parts):
        if (j + 2 < len(parts) and parts[j + 1] == ("lit", "-")
                and j != len(parts) - 2):
            a, b = parts[j], parts[j + 2]
            if a[0] not in ("lit", "esc") or b[0] not in ("lit", "esc"):
                raise RexError("range endpoint is a class escape")
            if ord(a[1]) > ord(b[1]):
                raise RexError("reversed range")
            chars.update(chr(x) for x in range(ord(a[1]), ord(b[1]) + 1))
            j += 3
        else:
            part = parts[j]
            if part[0] in ("lit", "esc"):
                chars.add(part[1])
            elif part[2]:
                complements.append(part[1])
            else:
                chars.update(part[1])
            j += 1
    return ("class", frozenset(chars), tuple(complements), neg), i + 1


def _cat(items):
    return ("cat", items) if len(items) != 1 else items[0]


def _alt(branches, items):
    branches.append(_cat(items))
    return ("alt", branches) if len(branches) != 1 else branches[0]


def _parse(pattern):
    frames = []
    branches, items = [], []
    groups = 0
    i = 0
    while i < len(pattern):
        c = pattern[i]
        if c == "(":
            capture = True
            i += 1
            if i < len(pattern) and pattern[i] == "?":
                if pattern[i:i + 2] != "?:":
                    raise RexError("unsupported group")
                capture = False
                i += 2
            if capture:
                groups += 1
            frames.append((branches, items, groups if capture else 0))
            branches, items = [], []
            continue
        if c == ")":
            if not frames:
                raise RexError("unbalanced parentheses")
            node = _alt(branches, items)
            branches, items, group = frames.pop()
            items.append(("group", group, node) if group else node)
            i += 1
            continue
        if c == "|":
            branches.append(_cat(items))
            items = []
            i += 1
            continue
        if c in "*+?{" :
            if not items or items[-1][0] in ("rep", "anchor"):
                raise RexError("nothing repeatable")
            if c == "*":
                lo, hi = 0, None
                i += 1
            elif c == "+":
                lo, hi = 1, None
                i += 1
            elif c == "?":
                lo, hi = 0, 1
                i += 1
            else:
                end = pattern.find("}", i + 1)
                if end < 0:
                    raise RexError("invalid repeat")
                body = pattern[i + 1:end]
                def count(digits):
                    significant = digits.lstrip("0")
                    if len(significant) > 4:
                        raise RexError("repeat count above 1000")
                    return int(significant or "0")
                if "," in body:
                    a, b = body.split(",", 1)
                    if not a.isascii() or not a.isdecimal() or (b and (not b.isascii() or not b.isdecimal())):
                        raise RexError("invalid repeat")
                    lo, hi = count(a), count(b) if b else None
                elif body.isascii() and body.isdecimal():
                    lo = hi = count(body)
                else:
                    raise RexError("invalid repeat")
                if lo > 1000 or (hi is not None and (hi > 1000 or hi < lo)):
                    raise RexError("invalid repeat count")
                i = end + 1
            lazy = i < len(pattern) and pattern[i] == "?"
            if lazy:
                i += 1
            items[-1] = ("rep", items[-1], lo, hi, lazy)
            continue
        if c == "}":
            raise RexError("unescaped closing brace")
        if c in "^$":
            node = ("anchor", c)
            i += 1
        elif c == ".":
            node = ("dot",)
            i += 1
        elif c == "[":
            node, i = _class(pattern, i)
        elif c == "\\":
            node, i = _escape(pattern, i)
        else:
            node = ("lit", c)
            i += 1
        items.append(node)
    if frames:
        raise RexError("unbalanced parentheses")
    return _alt(branches, items), groups


def _program(root):
    code = []
    def emit(op, arg=None, a=None, b=None):
        code.append([op, arg, a, b])
        return len(code) - 1
    def patch(outs, target):
        for pc, slot in outs:
            code[pc][slot] = target
    def join(x, y):
        patch(x[1], y[0])
        return x[0], y[1]
    def empty():
        pc = emit("jump")
        return pc, [(pc, 2)]
    def build(node):
        kind = node[0]
        if kind == "cat":
            result = empty()
            for child in node[1]:
                result = join(result, build(child))
            return result
        if kind == "alt":
            parts = node[1]
            result = build(parts[-1])
            for child in reversed(parts[:-1]):
                left = build(child)
                pc = emit("split", None, left[0], result[0])
                result = pc, left[1] + result[1]
            return result
        if kind == "group":
            start = emit("save", 2 * node[1])
            inside = build(node[2])
            end = emit("save", 2 * node[1] + 1)
            code[start][2] = inside[0]
            patch(inside[1], end)
            return start, [(end, 2)]
        if kind == "rep":
            child, lo, hi, lazy = node[1:]
            result = empty()
            for _ in range(lo):
                result = join(result, build(child))
            if hi is None:
                body = build(child)
                pc = emit("split")
                if lazy:
                    code[pc][3] = body[0]
                    exit_slot = 2
                else:
                    code[pc][2] = body[0]
                    exit_slot = 3
                patch(body[1], pc)
                result = join(result, (pc, [(pc, exit_slot)]))
            else:
                for _ in range(hi - lo):
                    body = build(child)
                    pc = emit("split")
                    if lazy:
                        code[pc][3] = body[0]
                        exit_slot = 2
                    else:
                        code[pc][2] = body[0]
                        exit_slot = 3
                    result = join(result, (pc, body[1] + [(pc, exit_slot)]))
            return result
        pc = emit(kind, node[1:] if len(node) > 1 else None)
        return pc, [(pc, 2)]
    old = sys.getrecursionlimit()
    try:
        sys.setrecursionlimit(max(old, 10000))
        start, outs = build(root)
    finally:
        sys.setrecursionlimit(old)
    end = emit("match")
    patch(outs, end)
    return code, start


class Match:
    def __init__(self, text, start, end, captures, count):
        self._text, self._span, self._captures, self._count = text, (start, end), captures, count

    def span(self):
        return self._span

    def group(self, n=0):
        if not isinstance(n, int) or n < 0 or n > self._count:
            raise IndexError("group index out of range")
        if n == 0:
            return self._text[self._span[0]:self._span[1]]
        a, b = self._captures[2*n:2*n+2]
        return None if a is None or b is None else self._text[a:b]

    def groups(self):
        return tuple(self.group(n) for n in range(1, self._count + 1))


class Pattern:
    def __init__(self, pattern):
        self.pattern = pattern
        root, self.group_count = _parse(pattern)
        self._code, self._start = _program(root)

    def _run(self, text, start_at=0, full=False):
        if not isinstance(text, str):
            raise TypeError("text must be str")
        code = self._code
        length = len(text)
        active = []
        candidate = None
        for pos in range(start_at, length + 1):
            seeds = active[:]
            if (not full and candidate is None) or (full and pos == 0):
                seeds.append((self._start, (None,) * (2 * (self.group_count + 1)), pos))
            ready = []
            seen = set()
            stack = list(reversed(seeds))
            found = None
            while stack:
                pc, caps, origin = stack.pop()
                if pc in seen:
                    continue
                seen.add(pc)
                op, arg, a, b = code[pc]
                if op == "jump":
                    stack.append((a, caps, origin))
                elif op == "split":
                    stack.append((b, caps, origin))
                    stack.append((a, caps, origin))
                elif op == "save":
                    updated = list(caps)
                    updated[arg] = pos
                    stack.append((a, tuple(updated), origin))
                elif op == "anchor":
                    if (arg[0] == "^" and pos == 0) or (arg[0] == "$" and pos == length):
                        stack.append((a, caps, origin))
                elif op == "match":
                    if not full or pos == length:
                        found = Match(text, origin, pos, caps, self.group_count)
                        break
                else:
                    ready.append((pc, caps, origin))
            if found is not None:
                candidate = found
            if pos == length:
                return candidate
            active = []
            ch = text[pos]
            for pc, caps, origin in ready:
                op, arg, a, _ = code[pc]
                good = (op == "lit" and ch == arg[0]) or (op == "dot" and ch != "\n")
                if op == "set":
                    good = (ch in arg[0]) != arg[1]
                elif op == "class":
                    inside = ch in arg[0] or any(ch not in excluded for excluded in arg[1])
                    good = inside != arg[2]
                if good:
                    active.append((a, caps, origin))
            if candidate is not None and not active:
                return candidate
        return candidate

    def search(self, text):
        return self._run(text)

    def fullmatch(self, text):
        return self._run(text, full=True)

    def find_all(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be str")
        result = []
        start = 0
        while start <= len(text):
            match = self._run(text, start)
            if match is None:
                break
            a, b = match.span()
            result.append((a, b))
            start = b + (a == b)
        return result


def compile(pattern):
    if not isinstance(pattern, str):
        raise TypeError("pattern must be str")
    try:
        return Pattern(pattern)
    except (RecursionError, OverflowError) as error:
        raise RexError("pattern too complex") from error


def search(pattern, text):
    return compile(pattern).search(text)


def fullmatch(pattern, text):
    return compile(pattern).fullmatch(text)


def find_all(pattern, text):
    return compile(pattern).find_all(text)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("error: expected PATTERN TEXT", file=sys.stderr)
        sys.exit(2)
    try:
        result = search(sys.argv[1], sys.argv[2])
    except RexError as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(2)
    if result is None:
        print("no match")
        sys.exit(1)
    print(*result.span())
