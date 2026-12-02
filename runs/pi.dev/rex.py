"""A prioritized regular-expression VM with no recursive parser or matcher."""

from string import punctuation


class RexError(Exception):
    """Invalid regular expression."""


_CLASSES = {
    'd': '0123456789',
    'w': 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_',
    's': ' \t\n\r\f\v',
}
_CONTROLS = dict(zip('ntrfv', '\n\t\r\f\v'))


def _escape(pattern, i):
    if i == len(pattern):
        raise RexError('trailing backslash')
    ch = pattern[i]
    if ch.lower() in _CLASSES and ch.isascii():
        return ('set', frozenset(_CLASSES[ch.lower()]), ch.isupper()), i + 1
    if ch in _CONTROLS:
        return ('lit', _CONTROLS[ch]), i + 1
    if ch in punctuation:
        return ('lit', ch), i + 1
    raise RexError(f'unsupported escape: \\{ch}')


def _class(pattern, i):
    negate = pattern[i:i + 1] == '^'
    i += negate
    tokens = []
    while i < len(pattern) and pattern[i] != ']':
        ch = pattern[i]
        i += 1
        if ch == '\\':
            item, i = _escape(pattern, i)
        else:
            item = ('dash' if ch == '-' else 'lit', ch)
        tokens.append(item)
    if i == len(pattern):
        raise RexError('unclosed character class')
    if not tokens:
        raise RexError('empty character class')
    chars, ranges, sets = set(), [], []
    j = 0
    while j < len(tokens):
        item = tokens[j]
        if j + 2 < len(tokens) and tokens[j + 1][0] == 'dash':
            other = tokens[j + 2]
            if item[0] == 'set' or other[0] == 'set':
                raise RexError('class escape used as range endpoint')
            if item[1] > other[1]:
                raise RexError('reversed character range')
            ranges.append((item[1], other[1]))
            j += 3
        else:
            if item[0] == 'set':
                sets.append(item[1:])
            else:
                chars.add(item[1])
            j += 1
    return ('class', (frozenset(chars), tuple(ranges), tuple(sets), negate)), i + 1


def _count(pattern, i):
    n = 0
    start = i
    while i < len(pattern) and '0' <= pattern[i] <= '9':
        n = n * 10 + ord(pattern[i]) - ord('0')
        if n > 1000:
            raise RexError('repeat count above 1000')
        i += 1
    return (None if i == start else n), i


def _quantifier(pattern, i):
    ch = pattern[i]
    i += 1
    if ch == '{':
        low, i = _count(pattern, i)
        high = low
        if low is not None and pattern[i:i + 1] == ',':
            high, i = _count(pattern, i + 1)
        if low is None or pattern[i:i + 1] != '}' or high is not None and low > high:
            raise RexError('invalid counted repeat')
        i += 1
    else:
        low, high = {'*': (0, None), '+': (1, None), '?': (0, 1)}[ch]
    lazy = pattern[i:i + 1] == '?'
    return low, high, lazy, i + lazy


def _sequence(items):
    if len(items) == 1:
        return items[0]
    return ('seq', sum(item[1] for item in items), items)


def _alternatives(items, branches):
    last = _sequence(items)
    if not branches:
        return last
    branches.append(last)
    return ('alt', min(branch[1] for branch in branches), branches)


def _parse(pattern):
    frames = []
    items, branches = [], []
    group = groups = i = 0
    while i < len(pattern):
        ch = pattern[i]
        i += 1
        if ch == '(':
            frames.append((group, items, branches))
            items, branches = [], []
            if pattern[i:i + 1] == '?':
                if pattern[i:i + 2] != '?:':
                    raise RexError('unsupported group prefix')
                group = 0
                i += 2
            else:
                groups += 1
                group = groups
        elif ch == ')':
            if not frames:
                raise RexError('unbalanced closing parenthesis')
            node = _alternatives(items, branches)
            # Keep a group boundary around otherwise unquantifiable anchors.
            node = ('group', node[1], group, node)
            group, items, branches = frames.pop()
            items.append(node)
        elif ch == '|':
            branches.append(_sequence(items))
            items = []
        elif ch in '*+?{':
            if not items or items[-1][0] in {'anchor', 'rep'}:
                raise RexError('quantifier needs an unquantified item')
            low, high, lazy, i = _quantifier(pattern, i - 1)
            child = items[-1]
            items[-1] = ('rep', child[1] * low, child, low, high, lazy)
        elif ch == '}':
            raise RexError('unmatched closing brace')
        elif ch == '\\':
            item, i = _escape(pattern, i)
            items.append((item[0], 1, item[1:]))
        elif ch == '[':
            item, i = _class(pattern, i)
            items.append(('class', 1, item[1:]))
        elif ch in '^$':
            items.append(('anchor', 0, ch))
        elif ch == '.':
            items.append(('dot', 1, ()))
        else:
            items.append(('lit', 1, (ch,)))
    if frames:
        raise RexError('unclosed parenthesis')
    return _alternatives(items, branches), groups


def _accepts(kind, arg, ch):
    if kind == 'lit':
        return ch == arg[0]
    if kind == 'dot':
        return ch != '\n'
    if kind == 'set':
        return (ch in arg[0]) != arg[1]
    chars, ranges, sets, negate = arg[0]
    return (ch in chars or any(lo <= ch <= hi for lo, hi in ranges)
            or any((ch in members) != invert for members, invert in sets)) != negate


class _Program:
    """Thompson instructions with demand-driven lowering of counted repeats.

    A node is lowered against a specific continuation. A finite repetition
    has a distinct continuation at each count; an unbounded tail loops back
    to its choice instruction. Lowering only reached instructions avoids
    eagerly copying entire subtrees for deeply nested counted repetitions.
    """

    def __init__(self, root, capture):
        self.instructions = [('end', None, None, 0)]
        self.capture = capture
        self.start = self._node(root, 0)

    def _emit(self, op, arg, dest, minimum):
        pc = len(self.instructions)
        self.instructions.append((op, arg, dest, minimum))
        return pc

    def _node(self, node, dest):
        op, length, *args = node
        minimum = length + self.instructions[dest][3]
        if op in {'lit', 'class', 'set', 'dot', 'anchor'}:
            return self._emit(op, args[0], dest, minimum)
        return self._emit('build', node, dest, minimum)

    def lower(self, pc, node, dest, minimum):
        kind = node[0]
        op, arg = 'jump', None
        if kind == 'seq':
            for child in reversed(node[2]):
                dest = self._node(child, dest)
        elif kind == 'alt':
            alternatives = [self._node(child, dest) for child in node[2]]
            dest = alternatives[-1]
            for first in reversed(alternatives[1:-1]):
                dest = self._emit('split', dest, first, minimum)
            op, arg, dest = 'split', dest, alternatives[0]
        elif kind == 'group':
            group, child = node[2:]
            if group and self.capture:
                dest = self._emit('save', 2 * group - 1, dest, self.instructions[dest][3])
                dest = self._node(child, dest)
                op, arg = 'save', 2 * group - 2
            else:
                dest = self._node(child, dest)
        elif kind == 'rep':
            child, low, high, lazy = node[2:]
            if high != 0:
                if high is None and low == 0:
                    again = pc
                else:
                    needed = max(low - 1, 0)
                    remaining = None if high is None else high - 1
                    again = dest if remaining == 0 else self._node(
                        ('rep', needed * child[1], child, needed, remaining, lazy), dest)
                body = self._node(child, again)
                if low:
                    dest = body
                elif lazy:
                    op, arg = 'split', body
                else:
                    op, arg, dest = 'split', dest, body
        instruction = (op, arg, dest, minimum)
        self.instructions[pc] = instruction
        return instruction


class Match:
    """A successful match and its capture offsets."""

    def __init__(self, text, span, captures):
        self._text = text
        self._span = span
        self._captures = captures

    def span(self):
        return self._span

    def group(self, n=0):
        if not isinstance(n, int) or not 0 <= n <= len(self._captures) // 2:
            raise IndexError('no such group')
        if n == 0:
            start, end = self._span
        else:
            start, end = self._captures[2 * n - 2:2 * n]
            if start is None:
                return None
        return self._text[start:end]

    def groups(self):
        return tuple(self.group(n) for n in range(1, len(self._captures) // 2 + 1))


def _check_text(text):
    if not isinstance(text, str):
        raise TypeError('text must be a string')


def _maximum(root):
    """Compute the longest possible width (None for unbounded)."""
    pending = [(root, False)]
    widths = {}
    while pending:
        node, ready = pending.pop()
        op = node[0]
        if op in {'seq', 'alt'}:
            children = node[2]
        elif op == 'group':
            children = (node[3],)
        elif op == 'rep':
            children = (node[2],)
        else:
            widths[id(node)] = node[1]
            continue
        if not ready:
            pending.append((node, True))
            pending.extend((child, False) for child in children)
            continue
        lengths = [widths[id(child)] for child in children]
        if op == 'rep':
            high = node[4]
            width = lengths[0]
            maximum = 0 if high == 0 or width == 0 else (
                None if high is None or width is None else high * width)
        elif None in lengths:
            maximum = None
        elif op == 'alt':
            maximum = max(lengths)
        else:
            maximum = sum(lengths)
        widths[id(node)] = maximum
    return widths[id(root)]


def _edge(root, reverse):
    """Find a mandatory predicate at the first or last consumed character."""
    pending = [root]
    while pending:
        node = pending.pop()
        op = node[0]
        if op == 'anchor' or op == 'rep' and node[4] == 0:
            continue
        if op == 'seq':
            pending.extend(node[2] if reverse else reversed(node[2]))
        elif op == 'group':
            pending.append(node[3])
        elif op == 'rep' and node[3] and node[2][1]:
            pending.append(node[2])
        elif op in {'lit', 'class', 'set', 'dot'}:
            return op, node[2]
        else:
            return None
    return None


class Pattern:
    """Parsed expression, reusable across independent matching calls."""

    def __init__(self, root, group_count):
        self.group_count = group_count
        self._root = root
        # Intersect mandatory predicates across alternatives; union sequences.
        required = {}
        pending = [(root, False)]
        while pending:
            node, ready = pending.pop()
            op = node[0]
            if op in {'lit', 'class', 'set'}:
                required[id(node)] = {(op, node[2]): None}
            elif op in {'anchor', 'dot'}:
                required[id(node)] = {}
            elif op in {'seq', 'alt'}:
                if not ready:
                    pending.append((node, True))
                    pending.extend((child, False) for child in node[2])
                else:
                    maps = [required[id(child)] for child in node[2]]
                    if op == 'seq':
                        merged = {}
                        for child_map in maps:
                            merged.update(child_map)
                    else:
                        merged = dict(maps[0])
                        for child_map in maps[1:]:
                            merged = {key: None for key in merged if key in child_map}
                    required[id(node)] = merged
            elif op == 'group':
                if ready:
                    required[id(node)] = required[id(node[3])]
                else:
                    pending.append((node, True))
                    pending.append((node[3], False))
            elif op == 'rep':
                if not node[3]:
                    required[id(node)] = {}
                elif ready:
                    required[id(node)] = required[id(node[2])]
                else:
                    pending.append((node, True))
                    pending.append((node[2], False))
        self._required = tuple(required[id(root)])
        self._start_anchor = False
        self._end_anchor = False
        self._first = _edge(root, False)
        self._last = _edge(root, True)
        self._maximum = _maximum(root)

    def _scan(self, text, full=False, all_spans=False):
        size = len(text)
        minimum = self._root[1]
        if minimum > size:
            return
        start = 0
        maximum = self._maximum
        last_start = 0 if full or self._start_anchor else size - minimum
        if full or self._end_anchor:
            if maximum is not None:
                start = max(0, size - maximum)
            if self._last and (not size or not _accepts(*self._last, text[-1])):
                return
        horizon = size
        for op, arg in self._required:
            if op == 'lit':
                last = text.rfind(arg[0], start)
            else:
                last = next((i for i in range(size - 1, start - 1, -1)
                             if _accepts(op, arg, text[i])), -1)
            if last < 0:
                return
            last_start = min(last_start, last)
            if (op, arg) == self._last:
                horizon = last + 1
                if maximum is not None and not (full or self._start_anchor):
                    if op == 'lit':
                        first = text.find(arg[0], start)
                    else:
                        first = next(i for i in range(start, horizon) if _accepts(op, arg, text[i]))
                    start = max(start, first + 1 - maximum)
        last_start = min(last_start, horizon - minimum)
        capture = not all_spans and self.group_count > 0
        program = _Program(self._root, capture)
        code = program.instructions
        visited = [None] * (horizon + 1)
        while start <= last_start:
            if self._first and (start == size or not _accepts(*self._first, text[start])):
                start += 1
                continue
            pos, pc = start, program.start
            saves = [None] * (2 * self.group_count) if capture else []
            trail, choices = [], []
            while True:
                row = visited[pos]
                if row is None:
                    row = visited[pos] = set()
                if pc not in row:
                    row.add(pc)
                    op, arg, dest, needed = code[pc]
                    if needed <= horizon - pos:
                        if op == 'build':
                            op, arg, dest, _ = program.lower(pc, arg, dest, needed)
                        if op == 'end':
                            if not full or pos == size:
                                yield (start, pos), saves
                                if not all_spans:
                                    return
                                # A successful path cannot have visited a position
                                # beyond its end. Future rows therefore contain
                                # only failed exploration and can be reused.
                                visited[pos] = None
                                start = pos if pos > start else pos + 1
                                break
                        elif op == 'split':
                            choices.append((arg, pos, len(trail)))
                            pc = dest
                            continue
                        elif op == 'save':
                            trail.append((arg, saves[arg]))
                            saves[arg] = pos
                            pc = dest
                            continue
                        elif op == 'jump' or op == 'anchor' and pos == (0 if arg == '^' else size):
                            pc = dest
                            continue
                        elif op != 'anchor' and pos < horizon and _accepts(op, arg, text[pos]):
                            pos += 1
                            pc = dest
                            continue
                if not choices:
                    start += 1
                    break
                pc, pos, checkpoint = choices.pop()
                while len(trail) > checkpoint:
                    slot, old = trail.pop()
                    saves[slot] = old

    def search(self, text):
        _check_text(text)
        result = next(self._scan(text), None)
        return None if result is None else Match(text, *result)

    def fullmatch(self, text):
        _check_text(text)
        result = next(self._scan(text, full=True), None)
        return None if result is None else Match(text, *result)

    def find_all(self, text):
        _check_text(text)
        return [span for span, _ in self._scan(text, all_spans=True)]


def compile(pattern):
    if not isinstance(pattern, str):
        raise TypeError('pattern must be a string')
    return Pattern(*_parse(pattern))


def search(pattern, text):
    return compile(pattern).search(text)


def fullmatch(pattern, text):
    return compile(pattern).fullmatch(text)


def find_all(pattern, text):
    return compile(pattern).find_all(text)


def _main(argv):
    import sys

    if len(argv) != 2:
        print('error: expected PATTERN TEXT', file=sys.stderr)
        return 2
    try:
        match = search(*argv)
    except RexError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2
    if match is None:
        print('no match')
        return 1
    print(*match.span())
    return 0


if __name__ == '__main__':
    import sys

    sys.exit(_main(sys.argv[1:]))
