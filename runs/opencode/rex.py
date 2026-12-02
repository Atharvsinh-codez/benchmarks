"""rex: a small regular expression engine with leftmost-first semantics."""

import sys

__all__ = [
    "RexError",
    "Match",
    "Pattern",
    "compile",
    "search",
    "fullmatch",
    "find_all",
]


class RexError(Exception):
    """Raised for every invalid pattern."""


# ---------------------------------------------------------------------------
# Character classes
# ---------------------------------------------------------------------------

_DIGITS = frozenset("0123456789")
_WORD = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_"
)
_SPACE = frozenset(" \t\n\r\f\v")
_CATEGORY_SETS = {"d": _DIGITS, "w": _WORD, "s": _SPACE}
_CONTROL_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "f": "\f",
    "v": "\v",
}


class _GeneralClass:
    """Fallback matcher for classes too large to expand to a set."""

    __slots__ = ("terms", "negated")

    def __init__(self, terms, negated):
        self.terms = terms
        self.negated = negated

    def match(self, ch):
        hit = False
        for term in self.terms:
            kind = term[0]
            if kind == "char":
                if ch == term[1]:
                    hit = True
                    break
            elif kind == "range":
                if term[1] <= ch <= term[2]:
                    hit = True
                    break
            else:  # category
                inside = ch in _CATEGORY_SETS[term[1]]
                if term[2]:
                    inside = not inside
                if inside:
                    hit = True
                    break
        return hit != self.negated


def _build_class(terms, negated):
    finite = set()
    negative_categories = []
    general = False
    for term in terms:
        kind = term[0]
        if kind == "char":
            finite.add(term[1])
        elif kind == "range":
            low = ord(term[1])
            high = ord(term[2])
            if high - low + 1 > 4096:
                general = True
            else:
                finite.update(chr(code) for code in range(low, high + 1))
        else:
            category, inverted = term[1], term[2]
            if inverted:
                negative_categories.append(_CATEGORY_SETS[category])
            else:
                finite.update(_CATEGORY_SETS[category])

    if general:
        return ["gen", _GeneralClass(terms, negated)]

    if negative_categories:
        excluded = set(negative_categories[0])
        for extra in negative_categories[1:]:
            excluded &= extra
        excluded -= finite
        # The class is the union of complements, i.e. the complement of the
        # intersection of the excluded sets (minus the positive members).
        return ["set", frozenset(excluded), not negated]

    return ["set", frozenset(finite), negated]


def _parse_escape(pattern, index):
    """Parse an escape outside a character class. Return (node, next_index)."""
    if index + 1 >= len(pattern):
        raise RexError("trailing backslash")
    ch = pattern[index + 1]
    if ch in "dDwWsS":
        category = ch.lower()
        inverted = ch.isupper()
        return _build_class([("cat", category, inverted)], False), index + 2
    if ch in _CONTROL_ESCAPES:
        return ["char", _CONTROL_ESCAPES[ch]], index + 2
    if ch.isalnum():
        raise RexError(f"unknown escape \\{ch}")
    return ["char", ch], index + 2


def _parse_class(pattern, index):
    """Parse a bracketed character class. Return (node, next_index)."""
    length = len(pattern)
    i = index + 1
    negated = False
    if i < length and pattern[i] == "^":
        negated = True
        i += 1

    items = []
    while True:
        if i >= length:
            raise RexError("unclosed character class")
        ch = pattern[i]
        if ch == "]":
            if not items:
                raise RexError("empty character class")
            i += 1
            break
        if ch == "\\":
            if i + 1 >= length:
                raise RexError("trailing backslash in character class")
            escaped = pattern[i + 1]
            if escaped in "dDwWsS":
                items.append(("cat", escaped.lower(), escaped.isupper()))
                i += 2
            elif escaped in _CONTROL_ESCAPES:
                items.append(("char", _CONTROL_ESCAPES[escaped]))
                i += 2
            elif escaped.isalnum():
                raise RexError(f"unknown escape \\{escaped}")
            else:
                items.append(("char", escaped))
                i += 2
        elif ch == "-":
            items.append(("hyphen",))
            i += 1
        else:
            items.append(("char", ch))
            i += 1

    if items and items[0][0] == "hyphen":
        items[0] = ("char", "-")
    if items and items[-1][0] == "hyphen":
        items[-1] = ("char", "-")

    terms = []
    position = 0
    while position < len(items):
        item = items[position]
        if item[0] != "hyphen":
            terms.append(item)
            position += 1
            continue

        previous = terms[-1] if terms else None
        following = items[position + 1] if position + 1 < len(items) else None
        if previous is None or following is None:
            terms.append(("char", "-"))
            position += 1
            continue
        if following[0] == "hyphen":
            raise RexError("character class range is missing an endpoint")
        if previous[0] == "cat" or following[0] == "cat":
            raise RexError("character class range endpoint cannot be a class escape")
        if previous[0] == "range" or following[0] == "range":
            terms.append(("char", "-"))
            position += 1
            continue
        low, high = previous[1], following[1]
        if low > high:
            raise RexError("reversed character class range")
        terms.append(("range", low, high))
        position += 2

    return _build_class(terms, negated), i


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

class _Context:
    __slots__ = ("group_index", "alternatives")

    def __init__(self, group_index):
        self.group_index = group_index
        self.alternatives = [[]]


def _concat(nodes):
    if not nodes:
        return ["empty"]
    if len(nodes) == 1:
        return nodes[0]
    return ["concat", nodes]


def _finish_context(context):
    alternatives = [_concat(nodes) for nodes in context.alternatives]
    if len(alternatives) == 1:
        return alternatives[0]
    return ["alt", alternatives]


def _parse_quantifier(pattern, index):
    """Parse a quantifier at `index`. Return ((min, max, greedy), next_index)."""
    length = len(pattern)
    ch = pattern[index]
    if ch == "*":
        minimum, maximum, i = 0, None, index + 1
    elif ch == "+":
        minimum, maximum, i = 1, None, index + 1
    elif ch == "?":
        minimum, maximum, i = 0, 1, index + 1
    else:  # '{'
        closing = pattern.find("}", index + 1)
        if closing < 0:
            raise RexError("unterminated counted repeat")
        body = pattern[index + 1:closing]
        pieces = body.split(",")
        if len(pieces) > 2 or not pieces[0]:
            raise RexError("invalid counted repeat")

        def number(text):
            if not text or not all("0" <= c <= "9" for c in text):
                raise RexError("invalid counted repeat")
            return int(text)

        minimum = number(pieces[0])
        if len(pieces) == 1:
            maximum = minimum
        elif pieces[1] == "":
            maximum = None
        else:
            maximum = number(pieces[1])
        if minimum > 1000 or (maximum is not None and maximum > 1000):
            raise RexError("count above 1000")
        if maximum is not None and maximum < minimum:
            raise RexError("counted repeat has a reversed range")
        i = closing + 1

    greedy = True
    if i < length and pattern[i] == "?":
        greedy = False
        i += 1
    return (minimum, maximum, greedy), i


def _parse(pattern):
    stack = [_Context(None)]
    group_count = 0
    i = 0
    length = len(pattern)
    while i < length:
        ch = pattern[i]
        current = stack[-1]

        if ch == "\\":
            node, i = _parse_escape(pattern, i)
            current.alternatives[-1].append(node)
        elif ch == "[":
            node, i = _parse_class(pattern, i)
            current.alternatives[-1].append(node)
        elif ch == ".":
            current.alternatives[-1].append(
                _build_class([("char", "\n")], True)
            )
            i += 1
        elif ch == "^":
            current.alternatives[-1].append(["astart"])
            i += 1
        elif ch == "$":
            current.alternatives[-1].append(["aend"])
            i += 1
        elif ch == "(":
            if pattern.startswith("(?:", i):
                group_index = None
                i += 3
            elif pattern.startswith("(?", i):
                raise RexError("unsupported group syntax")
            else:
                group_count += 1
                group_index = group_count
                i += 1
            stack.append(_Context(group_index))
        elif ch == ")":
            if len(stack) == 1:
                raise RexError("unbalanced closing parenthesis")
            finished = stack.pop()
            node = _finish_context(finished)
            if finished.group_index is not None:
                node = ["group", finished.group_index, node]
            else:
                node = ["noncap", node]
            stack[-1].alternatives[-1].append(node)
            i += 1
        elif ch == "|":
            current.alternatives.append([])
            i += 1
        elif ch in "*+?{":
            alternative = current.alternatives[-1]
            if not alternative:
                raise RexError("quantifier has nothing to repeat")
            last = alternative[-1]
            if last[0] in ("astart", "aend"):
                raise RexError("quantifier cannot be applied to an anchor")
            if last[0] == "repeat":
                raise RexError("quantifier directly follows another quantifier")
            (minimum, maximum, greedy), i = _parse_quantifier(pattern, i)
            alternative[-1] = ["repeat", last, minimum, maximum, greedy]
        elif ch == "}":
            raise RexError("unmatched closing brace")
        else:
            current.alternatives[-1].append(["char", ch])
            i += 1

    if len(stack) != 1:
        raise RexError("unbalanced opening parenthesis")
    return _finish_context(stack.pop()), group_count


# ---------------------------------------------------------------------------
# Compilation to a Pike VM program
# ---------------------------------------------------------------------------

_TARGET_FIELDS = {
    "set": (3,),
    "gen": (1,),
    "split": (1, 2),
    "jmp": (1,),
    "save": (2,),
    "astart": (1,),
    "aend": (1,),
    "match": (),
}


def _children(node):
    kind = node[0]
    if kind == "group":
        return (node[2],)
    if kind == "noncap":
        return (node[1],)
    if kind in ("alt", "concat"):
        return tuple(node[1])
    if kind == "repeat":
        return (node[1],)
    return ()


def _postorder(root):
    order = []
    stack = [(root, False)]
    while stack:
        node, visited = stack.pop()
        if visited:
            order.append(node)
        else:
            stack.append((node, True))
            children = _children(node)
            for child in reversed(children):
                stack.append((child, False))
    return order


def _build_program(root, fullmatch_mode):
    program = []

    def add(op, *fields):
        program.append([op, *fields])
        return len(program) - 1

    def patch(outs, target):
        for instruction, field in outs:
            program[instruction][field] = target

    def combine(left, right):
        if left[0] is None:
            return right
        if right[0] is None:
            return left
        patch(left[1], right[0])
        return (left[0], right[1])

    def ensure(fragment):
        if fragment[0] is not None:
            return fragment
        placeholder = add("jmp", None)
        return (placeholder, [(placeholder, 1)])

    def clone(fragment):
        start, _ = fragment
        if start is None:
            return (None, [])
        mapping = {}
        order = []
        stack = [start]
        while stack:
            instruction = stack.pop()
            if instruction in mapping:
                continue
            mapping[instruction] = None
            order.append(instruction)
            fields = _TARGET_FIELDS[program[instruction][0]]
            for field in fields:
                target = program[instruction][field]
                if target is not None and target not in mapping:
                    stack.append(target)
        base = len(program)
        for offset, old in enumerate(order):
            mapping[old] = base + offset
            program.append(list(program[old]))
        new_outs = []
        for old in order:
            new = mapping[old]
            instruction = program[new]
            for field in _TARGET_FIELDS[instruction[0]]:
                target = instruction[field]
                if target is None:
                    new_outs.append((new, field))
                else:
                    instruction[field] = mapping[target]
        return (mapping[start], new_outs)

    def star(fragment, greedy):
        fragment = ensure(fragment)
        if greedy:
            split = add("split", fragment[0], None)
            patch(fragment[1], split)
            return (split, [(split, 2)])
        split = add("split", None, fragment[0])
        patch(fragment[1], split)
        return (split, [(split, 1)])

    def plus(fragment, greedy):
        fragment = ensure(fragment)
        if greedy:
            split = add("split", fragment[0], None)
            patch(fragment[1], split)
            return (fragment[0], [(split, 2)])
        split = add("split", None, fragment[0])
        patch(fragment[1], split)
        return (fragment[0], [(split, 1)])

    def optional(fragment, greedy):
        fragment = ensure(fragment)
        if greedy:
            split = add("split", fragment[0], None)
            return (split, list(fragment[1]) + [(split, 2)])
        split = add("split", None, fragment[0])
        return (split, [(split, 1)] + list(fragment[1]))

    fragments = {}
    for node in _postorder(root):
        kind = node[0]
        if kind == "empty":
            fragment = (None, [])
        elif kind == "char":
            instruction = add("set", frozenset((node[1],)), False, None)
            fragment = (instruction, [(instruction, 3)])
        elif kind == "set":
            instruction = add("set", node[1], node[2], None)
            fragment = (instruction, [(instruction, 3)])
        elif kind == "gen":
            instruction = add("gen", node[1], None)
            fragment = (instruction, [(instruction, 1)])
        elif kind == "astart":
            instruction = add("astart", None)
            fragment = (instruction, [(instruction, 1)])
        elif kind == "aend":
            instruction = add("aend", None)
            fragment = (instruction, [(instruction, 1)])
        elif kind == "noncap":
            fragment = fragments[id(node[1])]
        elif kind == "group":
            child = fragments[id(node[2])]
            group_index = node[1]
            if child[0] is None:
                end_save = add("save", 2 * group_index + 1, None)
                start_save = add("save", 2 * group_index, end_save)
                fragment = (start_save, [(end_save, 2)])
            else:
                start_save = add("save", 2 * group_index, child[0])
                end_save = add("save", 2 * group_index + 1, None)
                patch(child[1], end_save)
                fragment = (start_save, [(end_save, 2)])
        elif kind == "concat":
            fragment = None
            for child in node[1]:
                child_fragment = fragments[id(child)]
                fragment = (
                    child_fragment if fragment is None
                    else combine(fragment, child_fragment)
                )
            if fragment is None:
                fragment = (None, [])
        elif kind == "alt":
            pieces = [ensure(fragments[id(child)]) for child in node[1]]
            fragment = pieces[-1]
            for piece in reversed(pieces[:-1]):
                split = add("split", piece[0], fragment[0])
                fragment = (split, list(piece[1]) + list(fragment[1]))
        else:  # repeat
            child = fragments[id(node[1])]
            minimum, maximum, greedy = node[2], node[3], node[4]
            if maximum == 0:
                fragment = (None, [])
            else:
                fragment = None
                for _ in range(minimum):
                    # Always clone: the stored fragment must stay pristine so
                    # that later copies do not follow targets patched by an
                    # earlier copy.
                    piece = clone(child)
                    fragment = piece if fragment is None else combine(fragment, piece)
                if maximum is None:
                    piece = star(clone(child), greedy)
                    fragment = piece if fragment is None else combine(fragment, piece)
                else:
                    for _ in range(maximum - minimum):
                        piece = optional(clone(child), greedy)
                        fragment = piece if fragment is None else combine(fragment, piece)
                if fragment is None:
                    fragment = (None, [])
        fragments[id(node)] = fragment

    root_fragment = fragments[id(root)]

    match_index = add("match")
    if fullmatch_mode:
        after_pattern = add("aend", None)
        if root_fragment[0] is None:
            pattern_start = after_pattern
        else:
            patch(root_fragment[1], after_pattern)
            pattern_start = root_fragment[0]
        start_assert = add("astart", pattern_start)
        end_save = add("save", 1, match_index)
        # The end assertion must run before the group-0 end save.
        program[after_pattern][1] = end_save
        start_save = add("save", 0, start_assert)
        start = start_save
    else:
        end_save = add("save", 1, match_index)
        if root_fragment[0] is None:
            pattern_start = end_save
        else:
            patch(root_fragment[1], end_save)
            pattern_start = root_fragment[0]
        start_save = add("save", 0, pattern_start)
        start = start_save

    return program, start


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------

class Match:
    """A successful match."""

    __slots__ = ("_pattern", "_text", "_caps")

    def __init__(self, pattern, text, caps):
        self._pattern = pattern
        self._text = text
        self._caps = caps

    def span(self):
        return (self._caps[0], self._caps[1])

    def group(self, n=0):
        if not isinstance(n, int) or n < 0 or n > self._pattern.group_count:
            raise IndexError("no such group")
        start = self._caps[2 * n]
        end = self._caps[2 * n + 1]
        if start < 0 or end < 0:
            return None
        return self._text[start:end]

    def groups(self):
        return tuple(
            self.group(index) for index in range(1, self._pattern.group_count + 1)
        )

    def __repr__(self):
        return f"<rex.Match span={self.span()}>"


class Pattern:
    """A compiled regular expression."""

    __slots__ = ("pattern", "group_count", "_search_program", "_search_start",
                 "_full_program", "_full_start", "_first_instructions",
                 "_can_match_empty")

    def __init__(self, pattern, group_count, search_program, search_start,
                 full_program, full_start):
        self.pattern = pattern
        self.group_count = group_count
        self._search_program = search_program
        self._search_start = search_start
        self._full_program = full_program
        self._full_start = full_start
        self._first_instructions, self._can_match_empty = (
            self._start_information(search_program, search_start)
        )

    @staticmethod
    def _start_information(program, start):
        """Find the consuming instructions a fresh start thread can reach."""
        first = []
        can_be_empty = False
        seen = set()
        stack = [start]
        while stack:
            pc = stack.pop()
            if pc in seen:
                continue
            seen.add(pc)
            instruction = program[pc]
            op = instruction[0]
            if op == "jmp":
                stack.append(instruction[1])
            elif op == "split":
                stack.append(instruction[1])
                stack.append(instruction[2])
            elif op == "save":
                stack.append(instruction[2])
            elif op in ("astart", "aend"):
                stack.append(instruction[1])
            elif op == "match":
                can_be_empty = True
            else:
                first.append(instruction)
        return first, can_be_empty

    def _could_start_with(self, ch):
        for instruction in self._first_instructions:
            if instruction[0] == "set":
                if (ch in instruction[1]) != instruction[2]:
                    return True
            elif instruction[1].match(ch):
                return True
        return False

    def _run(self, text, program, start_pc, first_position, new_starts,
             require_nonempty=False):
        text_length = len(text)
        slot_count = 2 * (self.group_count + 1)
        initial_caps = (-1,) * slot_count
        program_length = len(program)
        seen = [0] * program_length
        stamp = 1
        clist = []
        best = None
        cut = False

        def add(threads, marks, mark, pc, caps, position):
            nonlocal best, cut
            if cut:
                return
            stack = [(pc, caps)]
            while stack:
                pc, caps = stack.pop()
                if marks[pc] == mark:
                    continue
                marks[pc] = mark
                instruction = program[pc]
                op = instruction[0]
                if op == "jmp":
                    stack.append((instruction[1], caps))
                elif op == "split":
                    stack.append((instruction[2], caps))
                    stack.append((instruction[1], caps))
                elif op == "save":
                    slot = instruction[1]
                    new_caps = caps[:slot] + (position,) + caps[slot + 1:]
                    stack.append((instruction[2], new_caps))
                elif op == "astart":
                    if position == 0:
                        stack.append((instruction[1], caps))
                elif op == "aend":
                    if position == text_length:
                        stack.append((instruction[1], caps))
                elif op == "match":
                    if require_nonempty and caps[0] == caps[1]:
                        # Reject this empty accepting path and keep looking
                        # for a non-empty one at the same start position.
                        continue
                    best = caps
                    cut = True
                    return
                else:  # set or gen: a consuming instruction
                    threads.append((pc, caps))

        for position in range(first_position, text_length + 1):
            cut = False
            if new_starts:
                if best is None and (
                    self._can_match_empty
                    or (position < text_length
                        and self._could_start_with(text[position]))
                ):
                    add(clist, seen, stamp, start_pc, initial_caps, position)
            elif position == first_position:
                add(clist, seen, stamp, start_pc, initial_caps, position)

            # A match found while adding the new start thread is lower in
            # priority than the threads already in `clist`, so let those run.
            cut = False

            if position >= text_length:
                break

            ch = text[position]
            next_threads = []
            next_stamp = stamp + 1
            for pc, caps in clist:
                instruction = program[pc]
                if instruction[0] == "set":
                    if (ch in instruction[1]) != instruction[2]:
                        add(next_threads, seen, next_stamp,
                            instruction[3], caps, position + 1)
                else:
                    if instruction[1].match(ch):
                        add(next_threads, seen, next_stamp,
                            instruction[2], caps, position + 1)
                if cut:
                    break
            clist = next_threads
            stamp = next_stamp
            if not clist and (best is not None or not new_starts):
                break

        if best is None:
            return None
        return Match(self, text, best)

    def _search_at(self, text, position, require_nonempty=False):
        """Find the match starting at `position`, else the next one after it.

        Trying the anchored run first makes the common leftmost-match case
        cheap even when a large compiled repeat would otherwise keep thousands
        of parallel start threads alive.  The parallel run is still needed
        when no match starts exactly at `position`.
        """
        if len(self._search_program) > 1000:
            found = self._run(
                text, self._search_program, self._search_start,
                position, False, require_nonempty=require_nonempty,
            )
            if found is not None:
                return found
        return self._run(
            text, self._search_program, self._search_start,
            position, True, require_nonempty=require_nonempty,
        )

    def search(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        return self._search_at(text, 0)

    def fullmatch(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        return self._run(text, self._full_program, self._full_start, 0, False)

    def find_all(self, text):
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        spans = []
        position = 0
        text_length = len(text)
        while position <= text_length:
            found = self._search_at(text, position)
            if found is None:
                break
            start, end = found.span()
            spans.append((start, end))
            if start == end:
                # CPython's finditer also allows a non-empty match to begin
                # at the same position as an empty match; only if there is
                # none does it advance by one character.
                longer = self._run(
                    text, self._search_program, self._search_start,
                    start, False, require_nonempty=True,
                )
                if longer is None:
                    position = end + 1
                else:
                    long_start, long_end = longer.span()
                    spans.append((long_start, long_end))
                    position = long_end
            else:
                position = end
        return spans

    def __repr__(self):
        return f"<rex.Pattern {self.pattern!r}>"


def compile(pattern):
    """Compile `pattern` and return a Pattern."""
    if not isinstance(pattern, str):
        raise TypeError("pattern must be a string")
    try:
        ast, group_count = _parse(pattern)
        search_program, search_start = _build_program(ast, False)
        full_program, full_start = _build_program(ast, True)
    except RexError:
        raise
    except Exception:
        raise RexError("invalid pattern") from None
    return Pattern(
        pattern,
        group_count,
        search_program,
        search_start,
        full_program,
        full_start,
    )


def search(pattern, text):
    return compile(pattern).search(text)


def fullmatch(pattern, text):
    return compile(pattern).fullmatch(text)


def find_all(pattern, text):
    return compile(pattern).find_all(text)


def _main(argv):
    if len(argv) != 3:
        sys.stderr.write("usage: python rex.py PATTERN TEXT\n")
        return 2
    try:
        found = search(argv[1], argv[2])
    except RexError as error:
        sys.stderr.write(f"error: {error}\n")
        return 2
    if found is None:
        sys.stdout.write("no match\n")
        return 1
    start, end = found.span()
    sys.stdout.write(f"{start} {end}\n")
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
