"""ASCII-style regular expressions, implemented with an ordered NFA."""

from bisect import bisect_right
from string import punctuation
import sys


class RexError(Exception):
    """An invalid regular expression."""


_LIMIT = 0x110000
_DIGIT = ((48, 58),)
_WORD = ((48, 58), (65, 91), (95, 96), (97, 123))
_SPACE = ((9, 14), (32, 33))
_ESCAPE_CLASSES = {"d": _DIGIT, "w": _WORD, "s": _SPACE}
_CONTROL = dict(zip("ntrfv", "\n\t\r\f\v"))
_DOT = (0, 10, 11, _LIMIT)

_CHAR, _CLASS, _START, _END, _SAVE, _SPLIT, _JUMP, _ENTER, _AGAIN, _ACCEPT = range(10)
_SEQ, _ALT, _GROUP, _REPEAT = range(10, 14)


def _complement(ranges):
    end = 0
    result = []
    for lo, hi in ranges:
        if end < lo:
            result.append((end, lo))
        end = hi
    if end < _LIMIT:
        result.append((end, _LIMIT))
    return tuple(result)


def _boundaries(ranges, negate=False):
    merged = []
    for lo, hi in sorted(ranges):
        if merged and lo <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(hi, merged[-1][1])
        else:
            merged.append((lo, hi))
    if negate:
        merged = _complement(merged)
    return tuple(point for interval in merged for point in interval)


def _escape(pattern, i):
    if i == len(pattern):
        raise RexError("trailing backslash")
    ch = pattern[i]
    low = ch.lower()
    if low in _ESCAPE_CLASSES and ch in "dwsDWS":
        ranges = _ESCAPE_CLASSES[low]
        return (ranges if ch == low else _complement(ranges)), i + 1
    if ch in _CONTROL:
        return _CONTROL[ch], i + 1
    if ch in punctuation:
        return ch, i + 1
    raise RexError("unknown escape")


def _character_class(pattern, i):
    negate = i < len(pattern) and pattern[i] == "^"
    i += negate
    items = []
    while i < len(pattern) and pattern[i] != "]":
        ch = pattern[i]
        if ch == "\\":
            atom, i = _escape(pattern, i + 1)
            items.append((atom, False))
        else:
            items.append((ch, ch == "-"))
            i += 1
    if i == len(pattern):
        raise RexError("unclosed character class")
    if not items:
        raise RexError("empty character class")

    ranges = []
    for j, (atom, dash) in enumerate(items):
        if dash and 0 < j < len(items) - 1:
            left, right = items[j - 1][0], items[j + 1][0]
            if not isinstance(left, str) or not isinstance(right, str):
                raise RexError("range endpoint is a character class")
            if left > right:
                raise RexError("reversed character range")
            ranges.append((ord(left), ord(right) + 1))
        elif isinstance(atom, str):
            point = ord(atom)
            ranges.append((point, point + 1))
        else:
            ranges.extend(atom)
    return _boundaries(ranges, negate), i + 1


def _counts(pattern, i):
    def number(j):
        start = j
        value = 0
        while j < len(pattern) and "0" <= pattern[j] <= "9":
            value = value * 10 + (ord(pattern[j]) - 48)
            if value > 1000:
                raise RexError("repeat count exceeds 1000")
            j += 1
        return (None if j == start else value), j

    low, i = number(i)
    if low is None:
        raise RexError("expected repeat count")
    high = low
    if i < len(pattern) and pattern[i] == ",":
        high, i = number(i + 1)
    if i == len(pattern) or pattern[i] != "}":
        raise RexError("unclosed or malformed counted repeat")
    if high is not None and high < low:
        raise RexError("reversed repeat counts")
    return low, high, i + 1


class _Node:
    __slots__ = ("op", "arg", "minimum", "maximum")

    def __init__(self, op, arg, minimum=0, maximum=0):
        self.op = op
        self.arg = arg
        self.minimum = minimum
        self.maximum = maximum


def _sequence(items):
    if len(items) == 1:
        return items[0]
    maximum = (None if any(x.maximum is None for x in items)
               else sum(x.maximum for x in items))
    return _Node(_SEQ, items, sum(x.minimum for x in items), maximum)


def _finish_group(seq, branches, group):
    child = _sequence(seq)
    if branches:
        branches.append(child)
        maximum = (None if any(x.maximum is None for x in branches)
                   else max(x.maximum for x in branches))
        child = _Node(_ALT, branches, min(x.minimum for x in branches), maximum)
    if group:
        return _Node(_GROUP, (group, child), child.minimum, child.maximum)
    return child


def _parse(pattern):
    stack = []
    seq, branches, group = [], [], None
    group_count = 0
    repeatable = False
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        i += 1
        if ch == "(":
            stack.append((seq, branches, group))
            seq, branches = [], []
            if pattern.startswith("?:", i):
                group = None
                i += 2
            elif i < len(pattern) and pattern[i] == "?":
                raise RexError("unsupported group syntax")
            else:
                group_count += 1
                group = group_count
            repeatable = False
        elif ch == ")":
            if not stack:
                raise RexError("unmatched closing parenthesis")
            child = _finish_group(seq, branches, group)
            seq, branches, group = stack.pop()
            seq.append(child)
            repeatable = True
        elif ch == "|":
            branches.append(_sequence(seq))
            seq = []
            repeatable = False
        elif ch in "*+?{":
            if not repeatable:
                raise RexError("nothing repeatable before quantifier")
            if ch == "{":
                low, high, i = _counts(pattern, i)
            elif ch == "?":
                low, high = 0, 1
            else:
                low, high = int(ch == "+"), None
            lazy = i < len(pattern) and pattern[i] == "?"
            i += lazy
            child = seq[-1]
            if high == 0 or child.maximum == 0:
                maximum = 0
            elif high is None or child.maximum is None:
                maximum = None
            else:
                maximum = high * child.maximum
            seq[-1] = _Node(_REPEAT, (child, low, high, lazy),
                            low * child.minimum, maximum)
            repeatable = False
        elif ch in "^$":
            seq.append(_Node(_START if ch == "^" else _END, None))
            repeatable = False
        elif ch == "}":
            raise RexError("unmatched closing brace")
        else:
            if ch == "[":
                arg, i = _character_class(pattern, i)
                op = _CLASS
            elif ch == "\\":
                arg, i = _escape(pattern, i)
                op = _CHAR if isinstance(arg, str) else _CLASS
                if op == _CLASS:
                    arg = _boundaries(arg)
            elif ch == ".":
                op, arg = _CLASS, _DOT
            else:
                op, arg = _CHAR, ch
            seq.append(_Node(op, arg, 1, 1))
            repeatable = True
    if stack:
        raise RexError("unclosed parenthesis")
    return _finish_group(seq, branches, group), group_count


class _Label:
    __slots__ = ("pc",)


class _Scan:
    __slots__ = ("split", "body", "end")

    def __init__(self, split, body, end):
        self.split = split
        self.body = body
        self.end = end


def _bytecode(root):
    """Emit forward branches with labels, using an explicit compiler stack."""
    code = []
    scans = {}
    todo = [root]
    can_merge_save = False
    while todo:
        item = todo.pop()
        if isinstance(item, _Label):
            item.pc = len(code)
            can_merge_save = False
            continue
        if isinstance(item, _Scan):
            scans[len(code)] = item.body, item.end
            code.append(item.split)
            can_merge_save = False
            continue
        if not isinstance(item, _Node):
            if item[0] == _SAVE:
                if can_merge_save:
                    code[-1][1].append(item[1])
                else:
                    code.append((_SAVE, [item[1]], None))
                can_merge_save = True
                continue
            code.append(item)
            can_merge_save = False
            continue
        op, arg = item.op, item.arg
        if op == _SEQ:
            todo.extend(reversed(arg))
        elif op == _ALT:
            end = _Label()
            steps = []
            for branch in arg[:-1]:
                left, right = _Label(), _Label()
                steps.extend(((_SPLIT, left, right), left, branch,
                              (_JUMP, end, None), right))
            steps.extend((arg[-1], end))
            todo.extend(reversed(steps))
        elif op == _GROUP:
            group, child = arg
            todo.extend(((_SAVE, 2 * group - 1, None), child,
                         (_SAVE, 2 * group - 2, None)))
        elif op == _REPEAT:
            child, low, high, lazy = arg
            if high == 0:
                continue
            if low == high == 1 or (child.maximum == 0 and low):
                todo.append(child)
                continue
            body, end = _Label(), _Label()
            split = (_SPLIT, end, body) if lazy else (_SPLIT, body, end)
            if low == 0 and (high == 1 or child.maximum == 0):
                todo.extend((end, child, body, split))
            elif low == 0 and high is None:
                start = _Label()
                todo.extend((end, (_JUMP, start, None), child, body,
                             _Scan(split, child, end), start))
            elif low == 1 and high is None:
                todo.extend((end, _Scan(split, child, end), child, body))
            else:
                params = low, high, lazy, child.minimum
                again = (_AGAIN, params, body)
                if high is None:
                    again = _Scan(again, child, end)
                todo.extend((end, again, child, body, (_ENTER, params, end)))
        else:
            code.append((op, arg, None))
            can_merge_save = False
    code.append((_ACCEPT, None, None))
    instructions = tuple((op, a.pc if isinstance(a, _Label) else tuple(a) if op == _SAVE else a,
                          b.pc if isinstance(b, _Label) else b) for op, a, b in code)
    return instructions, {pc: (node, end.pc) for pc, (node, end) in scans.items()}


class Match:
    """The whole match and the spans of its participating captures."""

    __slots__ = ("_text", "_span", "_slots")

    def __init__(self, text, start, end, slots):
        self._text = text
        self._span = start, end
        self._slots = slots

    def span(self):
        return self._span

    def group(self, n=0):
        if not isinstance(n, int) or not 0 <= n <= len(self._slots) // 2:
            raise IndexError("no such group")
        if n == 0:
            start, end = self._span
        else:
            start, end = self._slots[2 * n - 2:2 * n]
            if start is None or end is None:
                return None
        return self._text[start:end]

    def groups(self):
        return tuple(self.group(n) for n in range(1, len(self._slots) // 2 + 1))


class _Run:
    """An ordered graph traversal with reusable (instruction, position) marks."""

    __slots__ = ("code", "text", "size", "seen", "contexts", "context_ids",
                 "bits", "guide", "relaxed")

    def __init__(self, code, scans, text, full=False):
        self.code = code
        self.text = text
        self.size = len(text)
        self.seen = [None] * (self.size + 1)
        self.contexts = [None]
        self.context_ids = {}
        counters = [a for op, a, _ in code if op == _ENTER]
        self.bits = (tuple(1 << i for i in range(len(code)))
                     if len(code) <= 256 and not counters else None)
        self.relaxed = None
        self.guide = (self._lookahead(scans, full) if len(text) >= 512 and
                      len(code) <= 150 and (len(counters) >= 2 or
                      any(max(low, high or 0) > 10 for low, high, _, _ in counters))
                      else None)

    def _context(self, parent, count):
        key = parent, count
        idx = self.context_ids.get(key)
        if idx is None:
            idx = len(self.contexts)
            self.context_ids[key] = idx
            self.contexts.append(key)
        return idx

    def _lookahead(self, loop_scans, full):
        """Compute possible suffix positions in bulk for large counter graphs.

        This pass only supplies a filter; it does not choose branches or
        captures. On an unbounded loop, assume every position can succeed
        at the back edge. That remains a safe overestimate.
        """
        code, size = self.code, self.size
        width = len(code)
        any_pos = (1 << (size + 1)) - 1
        last = 1 << size
        masks, rules, viable, scans = {}, {}, {}, {}
        # Many counter contexts have identical suffix sets. Share these so
        # deeply nested counts do not store one full-width bitset per state.
        shared = {}
        length = (size + 8) // 8
        distinct_budget = max(100, 40_000_000 // length)

        def mask_for(op, arg):
            mask = masks.get((op, arg))
            if mask is None:
                buf = bytearray((size + 7) // 8)
                for i, ch in enumerate(self.text):
                    if (ch == arg if op == _CHAR else bisect_right(arg, ord(ch)) & 1):
                        buf[i >> 3] |= 1 << (i & 7)
                mask = masks[op, arg] = int.from_bytes(buf, "little")
            return mask

        relation_cache, closure_cache = {}, {}

        def concatenate(left, right):
            result = {}
            for w1, m1 in left.items():
                for w2, m2 in right.items():
                    width = w1 + w2
                    result[width] = result.get(width, 0) | (m1 & (m2 >> w1))
            return result

        def union(target, other):
            for width, mask in other.items():
                target[width] = target.get(width, 0) | mask

        def relation(root):
            # A small finite-width loop body can be represented as one
            # bitset of legal starts for each distance it can consume.
            if root.maximum is None or root.maximum > 16:
                return None
            if root in relation_cache:
                return relation_cache[root]
            stack = [(root, False)]
            while stack:
                node, ready = stack.pop()
                if node in relation_cache:
                    continue
                op, arg = node.op, node.arg
                if op in (_CHAR, _CLASS):
                    value = {1: mask_for(op, arg)}
                elif op in (_START, _END):
                    value = {0: 1 if op == _START else last}
                else:
                    if op == _REPEAT and arg[2] == 0:
                        relation_cache[node] = {0: any_pos}
                        continue
                    if op == _REPEAT and (arg[2] is None or arg[2] > 16):
                        relation_cache[node] = None
                        continue
                    if op == _GROUP:
                        children = (arg[1],)
                    elif op == _REPEAT:
                        children = (arg[0],)
                    else:
                        children = arg
                    if not ready:
                        stack.append((node, True))
                        stack.extend((child, False) for child in children)
                        continue
                    parts = [relation_cache[child] for child in children]
                    if any(part is None for part in parts):
                        value = None
                    elif op == _GROUP:
                        value = parts[0]
                    elif op == _ALT:
                        value = {}
                        for part in parts:
                            union(value, part)
                    elif op == _SEQ:
                        value = {0: any_pos}
                        for part in parts:
                            value = concatenate(value, part)
                    else:
                        _, low, high, _ = arg
                        product = {0: any_pos}
                        value = product.copy() if low == 0 else {}
                        for count in range(1, high + 1):
                            product = concatenate(product, parts[0])
                            if count >= low:
                                union(value, product)
                relation_cache[node] = value
            return relation_cache[root]

        def closure(node, value):
            if not value:
                return 0
            entry = node, value
            if entry in closure_cache:
                return closure_cache[entry]
            edges = [(w, m) for w, m in relation(node).items() if w and m]
            if len(edges) == 1:
                step, reach = edges[0]
                while reach:
                    expanded_value = value | ((value >> step) & reach)
                    if expanded_value == value:
                        break
                    value = expanded_value
                    reach &= reach >> step
                    step *= 2
            elif edges:
                packed = [(step, mask.to_bytes(length, "little")) for step, mask in edges]
                reachable = bytearray(value.to_bytes(length, "little"))
                # All edges advance, so one backward pass suffices even
                # when the loop consumes a different length each time.
                for pos in range(value.bit_length() - 2, -1, -1):
                    byte, bit = pos >> 3, 1 << (pos & 7)
                    if reachable[byte] & bit:
                        continue
                    for step, mask in packed:
                        end = pos + step
                        if mask[byte] & bit and reachable[end >> 3] & (1 << (end & 7)):
                            reachable[byte] |= bit
                            break
                value = int.from_bytes(reachable, "little")
            if len(closure_cache) < 1024:
                closure_cache[entry] = value
            return value

        visiting = set()
        cyclic = False
        stack = [(0, False)]
        while stack:
            key, expanded = stack.pop()
            if key in viable:
                continue
            context, pc = divmod(key, width)
            op, a, b = code[pc]
            if expanded:
                values = [viable.get(child, any_pos) for child in rules.pop(key)]
                value = values[0]
                if len(values) == 2:
                    value |= values[1]
                if op == _START:
                    value &= 1
                elif op == _END:
                    value &= last
                elif op in (_CHAR, _CLASS):
                    value = (value >> 1) & mask_for(op, a)
                elif key in scans:
                    value = closure(scans.pop(key), value)
                viable[key] = shared.setdefault(value, value)
                if len(shared) > distinct_budget:
                    self.relaxed = self._relaxed_masks(full)
                    return None
                visiting.remove(key)
                continue
            if key in visiting:
                continue
            if op == _ACCEPT:
                viable[key] = last if full else any_pos
                continue
            if len(viable) + len(visiting) >= 150_000:
                self.relaxed = self._relaxed_masks(full)
                return None
            if op == _SPLIT:
                offset = context * width
                loop = loop_scans.get(pc)
                if loop is not None and relation(loop[0]) is not None:
                    scans[key] = loop[0]
                    children = (offset + loop[1],)
                else:
                    children = offset + a, offset + b
            elif op == _JUMP:
                children = (context * width + a,)
            elif op in (_ENTER, _AGAIN):
                low, high, _, _ = a
                if op == _ENTER:
                    parent, count, body, end = context, 0, pc + 1, b
                else:
                    parent, count = self.contexts[context]
                    count += 1
                    body, end = b, pc + 1
                children = (parent * width + end,) if count >= low else ()
                loop = loop_scans.get(pc)
                if count >= low and loop is not None and relation(loop[0]) is not None:
                    scans[key] = loop[0]
                elif count != high:
                    normalized = low if high is None and count >= low else count
                    counter = self._context(parent, normalized)
                    children += (counter * width + body,)
            else:
                children = (key + 1,)
            rules[key] = children
            visiting.add(key)
            stack.append((key, True))
            stack.extend((child, False) for child in children if child not in visiting)
            cyclic |= any(child in visiting for child in children)

        if cyclic:
            self.relaxed = self._relaxed_masks(full)
        shared = {value: value.to_bytes(length, "little") for value in shared}
        shared[any_pos] = any_pos.to_bytes(length, "little")
        shared[last] = last.to_bytes(length, "little")
        return {key: shared[value] for key, value in viable.items()}

    def _relaxed_masks(self, full):
        """Backward NFA pass, allowing any count after entering a repeat."""
        code, size = self.code, self.size
        epsilon = [0] * len(code)
        chars, anchors = [], []
        accept = 1 << (len(code) - 1)
        for pc, (op, a, b) in enumerate(code):
            flag = 1 << pc
            if op == _SPLIT:
                epsilon[a] |= flag
                epsilon[b] |= flag
            elif op == _JUMP:
                epsilon[a] |= flag
            elif op in (_CHAR, _CLASS):
                chars.append((flag, flag << 1, op, a))
            elif op in (_START, _END):
                anchors.append((flag, flag << 1, 0 if op == _START else size))
            elif op != _ACCEPT:
                epsilon[pc + 1] |= flag
                if op == _AGAIN or (op == _ENTER and a[0] == 0):
                    epsilon[b] |= flag

        def close(frontier):
            reachable = frontier
            while frontier:
                bit = frontier & -frontier
                frontier ^= bit
                fresh = epsilon[bit.bit_length() - 1] & ~reachable
                frontier |= fresh
                reachable |= fresh
            return reachable

        result = [0] * (size + 1)
        memo = {}
        after = 0
        for pos in range(size, -1, -1):
            ch = self.text[pos] if pos < size else None
            boundary = pos == 0 or pos == size
            state = after, ch
            now = None if boundary else memo.get(state)
            if now is None:
                frontier = accept if not full or pos == size else 0
                if ch is not None:
                    point = ord(ch)
                    for flag, next_flag, op, arg in chars:
                        if after & next_flag and (ch == arg if op == _CHAR
                                                  else bisect_right(arg, point) & 1):
                            frontier |= flag
                now = close(frontier)
                if boundary:
                    while True:
                        more = 0
                        for flag, next_flag, edge_pos in anchors:
                            if edge_pos == pos and now & next_flag:
                                more |= flag
                        if not more & ~now:
                            break
                        now = close(now | more)
                elif len(memo) < 4096:
                    memo[state] = now
            result[pos] = after = now
        return result

    def attempt(self, start, full):
        code, text, size, seen, bits = self.code, self.text, self.size, self.seen, self.bits
        guide = self.guide
        relaxed = self.relaxed
        width = len(code)
        alternatives, captures = [], []
        pc, pos, context = 0, start, 0
        while True:
            marked = seen[pos]
            if bits is not None:
                bit = bits[pc]
                fresh = marked is None or not marked & bit
                if fresh:
                    seen[pos] = bit if marked is None else marked | bit
            else:
                key = pc + width * context
                fresh = marked is None or key not in marked
                if marked is None:
                    seen[pos] = {key}
                elif fresh:
                    marked.add(key)
            if fresh and guide is not None:
                viable = guide.get(key)
                fresh = viable is None or bool(viable[pos >> 3] & (1 << (pos & 7)))
            if fresh and relaxed is not None:
                fresh = bool(relaxed[pos] & (1 << pc))
            if fresh:
                op, a, b = code[pc]
                if op == _CHAR:
                    if pos < size and text[pos] == a:
                        pc += 1
                        pos += 1
                        continue
                elif op == _CLASS:
                    if pos < size and bisect_right(a, ord(text[pos])) & 1:
                        pc += 1
                        pos += 1
                        continue
                elif op == _SPLIT:
                    alternatives.append((b, pos, context, len(captures)))
                    pc = a
                    continue
                elif op == _JUMP:
                    pc = a
                    continue
                elif op == _SAVE:
                    captures.append((pc, pos))
                    pc += 1
                    continue
                elif op == _START:
                    if pos == 0:
                        pc += 1
                        continue
                elif op == _END:
                    if pos == size:
                        pc += 1
                        continue
                elif op == _ACCEPT:
                    if not full or pos == size:
                        # A later non-overlapping search may start here.
                        # Successful states before this position are unreachable
                        # from any such search. Future failures stay cached.
                        seen[pos] = None
                        return pos, captures
                else:
                    low, high, lazy, minimum = a
                    if op == _ENTER:
                        parent, count, body, end = context, 0, pc + 1, b
                    else:
                        parent, count = self.contexts[context]
                        count += 1
                        body, end = b, pc + 1
                    if count >= low:
                        if count == high or minimum > size - pos:
                            pc, context = end, parent
                        else:
                            child = self._context(parent, low if high is None else count)
                            if lazy:
                                alternatives.append((body, pos, child, len(captures)))
                                pc, context = end, parent
                            else:
                                alternatives.append((end, pos, parent, len(captures)))
                                pc, context = body, child
                        continue
                    if (low - count) * minimum <= size - pos:
                        pc, context = body, self._context(parent, count)
                        continue
            if not alternatives:
                return None
            pc, pos, context, keep = alternatives.pop()
            del captures[keep:]


def _check_text(text):
    if not isinstance(text, str):
        raise TypeError("text must be a str")


class Pattern:
    """A reusable compiled pattern."""

    __slots__ = ("group_count", "_minimum", "_maximum", "_code", "_scans")

    def __init__(self, pattern):
        if not isinstance(pattern, str):
            raise TypeError("pattern must be a str")
        root, self.group_count = _parse(pattern)
        self._minimum = root.minimum
        self._maximum = root.maximum
        self._code, self._scans = _bytecode(root)

    def _match(self, text, start, result):
        end, captures = result
        slots = [None] * (2 * self.group_count)
        recorded = set()
        for pc, pos in reversed(captures):
            # A save instruction always writes the same slots. Only its last
            # execution on the winning path can affect the result.
            if pc not in recorded:
                recorded.add(pc)
                for slot in self._code[pc][1]:
                    slots[slot] = pos
        return Match(text, start, end, slots)

    def search(self, text):
        _check_text(text)
        last = len(text) - self._minimum
        if last >= 0:
            run = _Run(self._code, self._scans, text)
            for start in range(last + 1):
                result = run.attempt(start, False)
                if result is not None:
                    return self._match(text, start, result)
        return None

    def fullmatch(self, text):
        _check_text(text)
        size = len(text)
        if size < self._minimum or (self._maximum is not None and size > self._maximum):
            return None
        result = _Run(self._code, self._scans, text, True).attempt(0, True)
        return None if result is None else self._match(text, 0, result)

    def find_all(self, text):
        _check_text(text)
        last = len(text) - self._minimum
        spans = []
        if last >= 0:
            run = _Run(self._code, self._scans, text)
            start = 0
            while start <= last:
                result = run.attempt(start, False)
                if result is None:
                    start += 1
                else:
                    end, _ = result
                    spans.append((start, end))
                    start = end + (end == start)
        return spans


def compile(pattern):
    return Pattern(pattern)


def search(pattern, text):
    return compile(pattern).search(text)


def fullmatch(pattern, text):
    return compile(pattern).fullmatch(text)


def find_all(pattern, text):
    return compile(pattern).find_all(text)


def _main():
    if len(sys.argv) != 3:
        print("error: expected PATTERN and TEXT", file=sys.stderr)
        return 2
    try:
        match = search(sys.argv[1], sys.argv[2])
    except RexError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if match is None:
        print("no match")
        return 1
    print(*match.span())
    return 0


if __name__ == "__main__":
    sys.exit(_main())
