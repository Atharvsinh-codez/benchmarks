"""A regular-expression engine implemented with an ordered Thompson NFA."""
import sys


class RexError(Exception):
    """Raised for invalid patterns and invalid engine inputs."""


def _fail(message):
    raise RexError(message)


def _is_word(c):
    o = ord(c)
    return 48 <= o <= 57 or 65 <= o <= 90 or 97 <= o <= 122 or c == "_"


def _is_space(c):
    return c in " \t\n\r\f\v"


def _escape(pattern, i):
    if i + 1 >= len(pattern):
        _fail("trailing backslash")
    c = pattern[i + 1]
    controls = {"n": "\n", "t": "\t", "r": "\r", "f": "\f", "v": "\v"}
    if c in controls:
        value = controls[c]
        return ("pred", lambda x, v=value: x == v), i + 2, (value, True)
    classes = {
        "d": (lambda x: "0" <= x <= "9", False),
        "w": (_is_word, False), "s": (_is_space, False),
        "D": (lambda x: "0" <= x <= "9", True),
        "W": (_is_word, True), "S": (_is_space, True),
    }
    if c in classes:
        pred, inverse = classes[c]
        matcher = (lambda x, p=pred: not p(x)) if inverse else pred
        return ("pred", matcher), i + 2, (None, False, pred, inverse)
    if not c.isascii() or not (33 <= ord(c) <= 47 or 58 <= ord(c) <= 64 or 91 <= ord(c) <= 96 or 123 <= ord(c) <= 126):
        _fail("unknown escape \\" + c)
    return ("lit", c), i + 2, (c, True)


def _parse_class(p, i):
    n = len(p); j = i + 1
    negate = j < n and p[j] == "^"
    if negate: j += 1
    items = []
    while j < n and p[j] != "]":
        if p[j] == "\\":
            atom, j, info = _escape(p, j)
            if info[0] is None:
                items.append(("pred", info[2], info[3]))
            else:
                items.append(("lit", info[0]))
        else:
            items.append(("lit", p[j])); j += 1
    if j == n: _fail("unclosed character class")
    if not items: _fail("empty character class")
    ranges = []; predicates = []; k = 0
    while k < len(items):
        item = items[k]
        if item[0] == "pred":
            if k + 2 < len(items) and items[k + 1] == ("lit", "-"):
                _fail("class escape cannot start a range")
            predicates.append((item[1], item[2])); k += 1; continue
        if k + 1 < len(items) and items[k + 1] == ("lit", "-") and k + 2 < len(items):
            end = items[k + 2]
            if end[0] != "lit": _fail("class escape cannot end a range")
            if ord(item[1]) > ord(end[1]): _fail("reversed character range")
            ranges.append((item[1], end[1])); k += 3
        else:
            ranges.append((item[1], item[1])); k += 1
    ranges = tuple(ranges); predicates = tuple(predicates)
    def matches(ch, ranges=ranges, predicates=predicates, negate=negate):
        yes = any(a <= ch <= b for a, b in ranges)
        if not yes:
            for pred, inverse in predicates:
                if pred(ch) != inverse:
                    yes = True; break
        return not yes if negate else yes
    return ("pred", matches), j + 1


def _sequence(items):
    if not items: return ("empty",)
    if len(items) == 1: return items[0]
    return ("seq", tuple(items))


def _alternatives(alts):
    if len(alts) == 1: return alts[0]
    return ("alt", tuple(alts))


def _parse(pattern):
    # Frames store alternatives, current sequence and the enclosing group id.
    frames = [[[], [], None]]; group_count = 0; i = 0; n = len(pattern)
    while i < n:
        c = pattern[i]
        if c == "(":
            if i + 1 < n and pattern[i + 1] == "?":
                if pattern[i:i + 3] != "(?:": _fail("unsupported group extension")
                gid = None; i += 3
            else:
                group_count += 1; gid = group_count; i += 1
            frames.append([[], [], gid]); continue
        if c == ")":
            if len(frames) == 1: _fail("unmatched closing parenthesis")
            alts, seq, gid = frames.pop(); alts.append(_sequence(seq))
            node = _alternatives(alts)
            if gid is not None: node = ("group", gid, node)
            atom = node; i += 1
        elif c == "|":
            frames[-1][0].append(_sequence(frames[-1][1])); frames[-1][1] = []; i += 1; continue
        elif c == "[": atom, i = _parse_class(pattern, i)
        elif c == "\\": atom, i, _ = _escape(pattern, i)
        elif c == ".": atom = ("pred", lambda x: x != "\n"); i += 1
        elif c == "^": atom = ("bol",); i += 1
        elif c == "$": atom = ("eol",); i += 1
        elif c in "*+?": _fail("quantifier has nothing to repeat")
        elif c == "{": _fail("invalid counted repeat")
        elif c == "}": _fail("unmatched closing brace")
        else: atom = ("lit", c); i += 1
        if c == ")":
            if i < n and pattern[i] in "*+?{":
                # A closing group is an atom and may itself be quantified.
                pass
            else:
                frames[-1][1].append(atom)
                continue
        if i < n and pattern[i] in "*+?{":
            if c in "^$": _fail("quantifier cannot follow an anchor")

        if i < n and pattern[i] in "*+?{":
            q = pattern[i]
            if q == "{":
                end = pattern.find("}", i + 1)
                if end < 0: _fail("unclosed counted repeat")
                spec = pattern[i + 1:end]
                if "," in spec:
                    parts = spec.split(",")
                    if len(parts) != 2 or not parts[0].isascii() or not parts[0].isdigit() or (parts[1] and (not parts[1].isascii() or not parts[1].isdigit())):
                        _fail("invalid counted repeat")
                    lo = int(parts[0]); hi = int(parts[1]) if parts[1] else None
                else:
                    if not spec.isascii() or not spec.isdigit(): _fail("invalid counted repeat")
                    lo = hi = int(spec)
                if lo > 1000 or hi is not None and hi > 1000: _fail("repeat count exceeds 1000")
                if hi is not None and lo > hi: _fail("repeat lower bound exceeds upper bound")
                i = end + 1
            else:
                i += 1
                lo, hi = (0, None) if q == "*" else ((1, None) if q == "+" else (0, 1))
            greedy = True
            if i < n and pattern[i] == "?": greedy = False; i += 1
            atom = ("rep", atom, lo, hi, greedy)
            if i < n and pattern[i] in "*+?{": _fail("multiple quantifiers")
        frames[-1][1].append(atom)
    if len(frames) != 1: _fail("unclosed parenthesis")
    alts, seq, _ = frames[0]; alts.append(_sequence(seq))
    return _alternatives(alts), group_count


def _compile_tree(root, groups):
    # Fragments are (entry pc, list of unpatched (pc, field) exits).
    code = []; values = []; tasks = [("visit", root)]
    def emit(op, arg=None, x=None, y=None):
        pc = len(code); code.append([op, arg, x, y]); return pc
    def join(a, b):
        for pc, field in a[1]: code[pc][field] = b[0]
        return (a[0], b[1])
    while tasks:
        action, data = tasks.pop()
        if action == "visit":
            node = data; typ = node[0]
            if typ in ("lit", "pred", "bol", "eol", "empty"):
                pc = emit(typ, node[1] if typ in ("lit", "pred") else None)
                values.append((pc, [(pc, 2)]))
            elif typ in ("star", "optional"):
                child, greedy = node[1], node[2]
                tasks.append(("quant_done", (typ, greedy)))
                tasks.append(("visit", child))
            elif typ == "seq":
                tasks.append(("seq_done", len(node[1])))
                for child in reversed(node[1]): tasks.append(("visit", child))
            elif typ == "alt":
                tasks.append(("alt_done", len(node[1])))
                for child in reversed(node[1]): tasks.append(("visit", child))
            elif typ == "group":
                tasks.append(("group_done", node[1])); tasks.append(("visit", node[2]))
            elif typ == "rep":
                child, lo, hi, greedy = node[1:]
                parts = [child] * lo
                if hi is None:
                    parts.append(("star", child, greedy))
                else:
                    parts.extend([("optional", child, greedy)] * (hi - lo))
                tasks.append(("visit", ("seq", tuple(parts))))
            elif typ == "star" or typ == "optional":
                child, greedy = node[1], node[2]
                tasks.append(("quant_done", (typ, greedy)))
                tasks.append(("visit", child))
        elif action == "seq_done":
            count = data
            parts = values[-count:] if count else []
            if count: del values[-count:]
            if not parts:
                pc = emit("empty"); parts = [(pc, [(pc, 2)])]
            cur = parts[0]
            for part in parts[1:]: cur = join(cur, part)
            values.append(cur)
        elif action == "alt_done":
            count = data; parts = values[-count:]; del values[-count:]
            cur = parts[-1]
            for part in reversed(parts[:-1]):
                split = emit("split", None, part[0], cur[0])
                cur = (split, part[1] + cur[1])
            values.append(cur)
        elif action == "group_done":
            child = values.pop(); gid = data
            end = emit("save", gid * 2, None)
            for pc, field in child[1]: code[pc][field] = end
            begin = emit("save", gid * 2 - 1, child[0])
            values.append((begin, [(end, 2)]))
        elif action == "quant_done":
            child = values.pop(); kind, greedy = data
            split = emit("split")
            if kind == "star":
                if greedy: code[split][2], code[split][3] = child[0], None
                else: code[split][2], code[split][3] = None, child[0]
                for pc, field in child[1]: code[pc][field] = split
                exit_field = 3 if greedy else 2
                values.append((split, [(split, exit_field)]))
            else:
                if greedy: code[split][2], code[split][3] = child[0], None
                else: code[split][2], code[split][3] = None, child[0]
                exit_field = 3 if greedy else 2
                values.append((split, child[1] + [(split, exit_field)]))
    if len(values) != 1: _fail("internal compiler error")
    start, outs = values[0]
    match = emit("match")
    for pc, field in outs: code[pc][field] = match
    return code, start


# The parser emits repeat nodes; this wrapper expands counted forms through the
# iterative compiler using star/optional pseudo-nodes.
_original_parse = _parse

def _parse(pattern):
    root, groups = _original_parse(pattern)
    return root, groups

# Augment parser-generated repeat nodes into compiler-supported pseudo nodes.
# (Handled in _compile_tree's repeat branch.)
_compile_tree_base = _compile_tree

# Extend compiler dispatch by normalizing repeat nodes iteratively before compile.
def _compile_tree(root, groups):
    # Normalize counted repeats to sequence/star/optional, traversing without recursion.
    rebuilt = {}; stack = [(root, False)]
    while stack:
        node, done = stack.pop()
        typ = node[0]
        children = node[1] if typ == "seq" or typ == "alt" else ((node[2],) if typ == "group" else ((node[1],) if typ == "rep" else ()))
        if not done:
            stack.append((node, True))
            for child in reversed(children): stack.append((child, False))
            continue
        mapped = [rebuilt[id(ch)] for ch in children]
        if typ in ("seq", "alt"): val = (typ, tuple(mapped))
        elif typ == "group": val = ("group", node[1], mapped[0])
        elif typ == "rep":
            child = mapped[0]; lo, hi, greedy = node[2:]
            items = [child] * lo
            if hi is None: items.append(("star", child, greedy))
            else: items.extend([("optional", child, greedy)] * (hi-lo))
            val = ("seq", tuple(items))
        else: val = node
        rebuilt[id(node)] = val
    # Convert pseudo quantifiers to a form the compiler recognizes via task expansion.
    root = rebuilt[id(root)]
    return _compile_tree_base(root, groups)


class Match:
    __slots__ = ("_text", "_spans")
    def __init__(self, text, spans): self._text, self._spans = text, spans
    def span(self): return self._spans[0]
    def group(self, n=0):
        if not isinstance(n, int) or n < 0 or n >= len(self._spans): raise IndexError("no such group")
        s, e = self._spans[n]
        return None if s is None else self._text[s:e]
    def groups(self): return tuple(self.group(i) for i in range(1, len(self._spans)))


class Pattern:
    __slots__ = ("pattern", "group_count", "_code", "_start")
    def __init__(self, pattern):
        self.pattern = pattern
        tree, self.group_count = _parse(pattern)
        self._code, self._start = _compile_tree(tree, self.group_count)

    def _at(self, text, start, require_end=False):
        code = self._code; n = len(text); slots = (self.group_count + 1) * 2
        initial = (self._start, (start,) + (None,) * (slots - 1))
        current = []; seen = set(); stack = [initial]
        def add(seed, pos, out, visited):
            todo = [seed]
            while todo:
                pc, caps = todo.pop()
                if pc in visited: continue
                visited.add(pc)
                ins = code[pc]; op = ins[0]
                if op == "split":
                    todo.append((ins[3], caps)); todo.append((ins[2], caps))
                elif op == "save":
                    changed = caps[:ins[1]] + (pos,) + caps[ins[1]+1:]
                    todo.append((ins[2], changed))
                elif op == "empty": todo.append((ins[2], caps))
                elif op == "bol":
                    if pos == 0: todo.append((ins[2], caps))
                elif op == "eol":
                    if pos == n: todo.append((ins[2], caps))
                elif op == "repeat":
                    # Repeat subprograms are lowered lazily by a counterless bounded
                    # expansion at compile time in the intended syntax. Runtime handles
                    # it as a zero-width epsilon only for empty child; otherwise no match.
                    sub, lo, hi, greedy = ins[1]
                    if lo == 0: todo.append((pc+1, caps))
                else: out.append((pc, caps))
        add(initial, start, current, seen)
        pos = start; candidate = None
        while True:
            next_threads = []; next_seen = set(); blocked_by_match = False
            for pc, caps in current:
                ins = code[pc]; op = ins[0]
                if op == "match" and (not require_end or pos == n):
                    candidate = (caps, pos)
                    blocked_by_match = True
                    break
                if pos < n and ((op == "lit" and text[pos] == ins[1]) or (op == "pred" and ins[1](text[pos]))):
                    add((ins[2], caps), pos + 1, next_threads, next_seen)
            if blocked_by_match:
                # Only threads before the first match have higher priority. Continue
                # them to honor greedy and ordered-alternation preference.
                current = next_threads
                if not current: return candidate
            elif not next_threads:
                return candidate
            else:
                current = next_threads
            if pos >= n:
                return candidate
            pos += 1
            # Keep the latest acceptable match while higher-priority paths survive.

    def search(self, text):
        if not isinstance(text, str): raise TypeError("text must be str")
        return self._search_from(text, 0)

    def _search_from(self, text, offset=0):
        # Run all candidate starts from offset through one ordered NFA simulation.
        # Later starts are lower priority than every still-live earlier start,
        # so this preserves leftmost-first matching without rescanning suffixes.
        code = self._code; n = len(text); slots = (self.group_count + 1) * 2
        current = []; seen = set(); candidate = None

        def add(seed, pos, out, visited):
            todo = [seed]
            while todo:
                pc, caps = todo.pop()
                if pc in visited: continue
                visited.add(pc)
                ins = code[pc]; op = ins[0]
                if op == "split":
                    todo.append((ins[3], caps)); todo.append((ins[2], caps))
                elif op == "save":
                    changed = caps[:ins[1]] + (pos,) + caps[ins[1]+1:]
                    todo.append((ins[2], changed))
                elif op == "empty": add_seed = (ins[2], caps); todo.append(add_seed)
                elif op == "bol":
                    if pos == 0: todo.append((ins[2], caps))
                elif op == "eol":
                    if pos == n: todo.append((ins[2], caps))
                else: out.append((pc, caps))

        pos = offset
        while pos <= n:
            # Add a new start after all older starts. Captures slot zero is the
            # start offset and also lets the final match report its left edge.
            if candidate is None:
                caps = (pos,) + (None,) * (slots - 1)
                add((self._start, caps), pos, current, seen)
            next_threads = []; next_seen = set(); stopped = False
            for pc, caps in current:
                ins = code[pc]; op = ins[0]
                if op == "match":
                    candidate = (caps, pos)
                    # Threads before this match have higher priority; all later
                    # ones are lower priority and cannot affect this result.
                    stopped = True
                    break
                if pos < n and ((op == "lit" and text[pos] == ins[1]) or
                                (op == "pred" and ins[1](text[pos]))):
                    add((ins[2], caps), pos + 1, next_threads, next_seen)
            if candidate is not None and not next_threads:
                caps, end = candidate
                start = caps[0]
                spans = [(start, end)]
                for g in range(1, self.group_count + 1):
                    spans.append((caps[g*2-1], caps[g*2]))
                return Match(text, spans)
            if pos == n:
                break
            current, seen = next_threads, next_seen
            pos += 1
        if candidate is None: return None
        caps, end = candidate
        start = caps[0]
        spans = [(start, end)] + [(caps[g*2-1], caps[g*2]) for g in range(1, self.group_count + 1)]
        return Match(text, spans)

    def fullmatch(self, text):
        if not isinstance(text, str): raise TypeError("text must be str")
        result = self._at(text, 0, True)
        if result is None: return None
        caps, end = result
        spans = [(0, end)] + [(caps[g*2-1], caps[g*2]) for g in range(1, self.group_count+1)]
        return Match(text, spans) if end == len(text) else None

    def find_all(self, text):
        if not isinstance(text, str): raise TypeError("text must be str")
        result = []; pos = 0
        while pos <= len(text):
            m = self._search_from(text, pos)
            if m is None: break
            s, e = m.span(); result.append((s, e)); pos = e if e > s else e + 1
        return result



def compile(pattern):
    if not isinstance(pattern, str): raise TypeError("pattern must be str")
    try: return Pattern(pattern)
    except RexError: raise
    except Exception as exc: raise RexError("invalid pattern") from None


def search(pattern, text): return compile(pattern).search(text)
def fullmatch(pattern, text): return compile(pattern).fullmatch(text)
def find_all(pattern, text): return compile(pattern).find_all(text)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("usage: rex.py PATTERN TEXT", file=sys.stderr); return 2
    try:
        m = search(argv[0], argv[1])
    except RexError as exc:
        print("error: " + str(exc), file=sys.stderr); return 2
    if m is None:
        print("no match"); return 1
    print(m.span()[0], m.span()[1]); return 0


if __name__ == "__main__":
    raise SystemExit(main())
