"""corelib: small utilities. Each docstring is the specification."""

import math


class CycleError(ValueError):
    """Raised by topo_sort when the dependencies contain a cycle."""


def topo_sort(deps):
    """Order nodes so that every node comes after everything it depends on.

    `deps` maps a node to a list, tuple or set of the nodes it depends on.
    A node that appears only as a dependency is still part of the result
    (it depends on nothing). Duplicate dependencies count once.

    The order is built one node at a time: at each step, output the smallest
    node (by `<`) whose dependencies have all been output already.
    Example: {"b": ["a"], "c": [], "a": []} returns ["a", "b", "c"].

    Raises CycleError if no complete order exists. A node that depends on
    itself is a cycle. An empty dict returns [].
    `deps` and the collections inside it must not be modified.
    """
    nodes = list(deps)
    for value in deps.values():
        for node in value:
            if node not in deps:
                nodes.append(node)
    depsets = {n: set(deps.get(n, ())) for n in nodes}
    order = []
    done = set()
    pending = set(nodes)
    while pending:
        ready = [n for n in pending if depsets[n].issubset(done)]
        if not ready:
            raise CycleError("dependency cycle")
        node = min(ready)
        order.append(node)
        done.add(node)
        pending.remove(node)
    return order


def parse_csv_line(line):
    """Split one CSV line (no line break in it) into a list of field strings.

    Fields are separated by commas. An unquoted field is kept exactly as
    written, including spaces. A field may be wrapped in double quotes; the
    opening quote must be the first character of the field and the closing
    quote must be followed by a comma or the end of the line. Inside a quoted
    field a comma is ordinary text and two double quotes ("") mean one
    literal double quote.

    The empty line returns ['']. A trailing comma produces a final empty
    field: 'a,' returns ['a', ''].
    Raises ValueError for an unterminated quoted field, for text directly
    after a closing quote, and for a double quote inside an unquoted field.
    """
    if not isinstance(line, str):
        raise TypeError("line must be str")
    fields = []
    i = 0
    n = len(line)
    while True:
        if i < n and line[i] == '"':
            i += 1
            chars = []
            while True:
                if i == n:
                    raise ValueError("unterminated quoted field")
                if line[i] == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        chars.append('"')
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    chars.append(line[i])
                    i += 1
            if i < n and line[i] != ',':
                raise ValueError("text after closing quote")
            fields.append(''.join(chars))
        else:
            start = i
            while i < n and line[i] != ',':
                if line[i] == '"':
                    raise ValueError("quote inside unquoted field")
                i += 1
            fields.append(line[start:i])
        if i == n:
            return fields
        i += 1


def compare_versions(a, b):
    """Compare two versions; return -1 if a < b, 0 if equal, 1 if a > b.

    A version is MAJOR.MINOR.PATCH with an optional -PRERELEASE suffix,
    for example '1.4.0' or '2.0.0-rc.1'. Everything after the first '-' is
    the prerelease.

    MAJOR, MINOR and PATCH are decimal integers compared numerically. They
    have no leading zeros ('0' itself is fine, '01' is not).
    A prerelease is one or more identifiers separated by dots. Each
    identifier is non-empty and uses only 0-9, A-Z, a-z and '-'. An identifier
    made only of digits is numeric and has no leading zeros.

    Ordering:
    - Compare MAJOR, then MINOR, then PATCH.
    - A version with a prerelease is lower than the same version without one.
    - Prereleases are compared identifier by identifier: two numeric
      identifiers compare as integers; a numeric identifier is lower than a
      non-numeric one; two non-numeric identifiers compare as ASCII strings.
      If all shared identifiers are equal, the prerelease with fewer
      identifiers is lower.

    Anything that does not match this format raises ValueError.
    """
    def parse(v):
        if not isinstance(v, str):
            raise ValueError("invalid version")
        core, sep, pre = v.partition("-")
        parts = core.split(".")
        if len(parts) != 3:
            raise ValueError("invalid version")
        for part in parts:
            if not part.isdigit() or not part.isascii():
                raise ValueError("invalid version")
            if len(part) > 1 and part[0] == "0":
                raise ValueError("invalid version")
        ids = None
        if sep:
            ids = pre.split(".")
            if not ids or any(not ident for ident in ids):
                raise ValueError("invalid prerelease")
            for ident in ids:
                for ch in ident:
                    if not (ch.isascii() and (ch.isdigit() or ch.isalpha() or ch == "-")):
                        raise ValueError("invalid prerelease")
                if ident.isdigit() and len(ident) > 1 and ident[0] == "0":
                    raise ValueError("invalid prerelease")
        return [(len(p), p) for p in parts], ids

    core_a, pre_a = parse(a)
    core_b, pre_b = parse(b)
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    if pre_a is None and pre_b is None:
        return 0
    if pre_a is None:
        return 1
    if pre_b is None:
        return -1
    for x, y in zip(pre_a, pre_b):
        if x == y:
            continue
        x_num = x.isdigit()
        y_num = y.isdigit()
        if x_num and y_num:
            return -1 if (len(x), x) < (len(y), y) else 1
        if x_num:
            return -1
        if y_num:
            return 1
        return -1 if x < y else 1
    if len(pre_a) == len(pre_b):
        return 0
    return -1 if len(pre_a) < len(pre_b) else 1


class TokenBucket:
    """Token bucket rate limiter.

    `capacity` is a number above 0 and `refill_per_second` is a number of at
    least 0; otherwise ValueError. `clock` is a function with no arguments
    that returns the current time in seconds as a float. It never goes backwards.

    The bucket starts full. Tokens are added continuously at
    `refill_per_second` (fractions of a second count) and the bucket never
    holds more than `capacity`.

    `allow(cost=1)` returns True and removes `cost` tokens if the bucket holds
    at least `cost` tokens. Otherwise it returns False and removes nothing.
    `cost` must be above 0, otherwise ValueError. A cost above `capacity`
    always returns False.
    """

    def __init__(self, capacity, refill_per_second, clock):
        if not isinstance(capacity, (int, float)) or isinstance(capacity, bool) or (isinstance(capacity, float) and not math.isfinite(capacity)) or capacity <= 0:
            raise ValueError("capacity must be above 0")
        if not isinstance(refill_per_second, (int, float)) or isinstance(refill_per_second, bool) or (isinstance(refill_per_second, float) and not math.isfinite(refill_per_second)) or refill_per_second < 0:
            raise ValueError("refill_per_second must be at least 0")
        self.capacity = capacity
        self.rate = refill_per_second
        self.clock = clock
        self.tokens = self.capacity
        self.last = clock()

    def allow(self, cost=1):
        if not isinstance(cost, (int, float)) or isinstance(cost, bool) or (isinstance(cost, float) and not math.isfinite(cost)) or cost <= 0:
            raise ValueError("cost must be above 0")
        now = self.clock()
        if now < self.last:
            now = self.last
        elapsed = now - self.last
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
        self.last = now
        if cost > self.tokens:
            return False
        self.tokens -= cost
        return True


def split_amount(total_cents, weights):
    """Split an integer amount of cents in proportion to integer weights.

    Returns a list of integers, one per weight, that adds up to exactly
    `total_cents`. Each entry first receives its exact proportional share
    rounded down. The cents left over are then handed out one each to the
    entries with the largest fractional remainders; ties go to the earlier entry.
    Example: split_amount(100, [1, 1, 1]) returns [34, 33, 33].

    The result must be exact for arbitrarily large integers.
    `total_cents` must be an int of at least 0. `weights` must be a non-empty
    list of ints of at least 0 that are not all zero. Otherwise ValueError.
    """
    if not isinstance(total_cents, int) or isinstance(total_cents, bool) or total_cents < 0:
        raise ValueError("total_cents must be an int of at least 0")
    if not isinstance(weights, list) or not weights:
        raise ValueError("weights must be a non-empty list")
    for w in weights:
        if not isinstance(w, int) or isinstance(w, bool) or w < 0:
            raise ValueError("weights must be ints of at least 0")
    total_weight = sum(weights)
    if total_weight == 0:
        raise ValueError("weights must not be all zero")
    base = [total_cents * w // total_weight for w in weights]
    remainders = [total_cents * w % total_weight for w in weights]
    leftover = total_cents - sum(base)
    for index in sorted(range(len(weights)), key=lambda i: (-remainders[i], i))[:leftover]:
        base[index] += 1
    return base


def wrap_text(text, width):
    """Wrap text into lines of at most `width` characters.

    Words are the maximal runs of non-whitespace characters; any whitespace
    (spaces, tabs, line breaks) separates words. Lines are filled greedily:
    a word goes on the current line if it fits after a single space,
    otherwise it starts a new line. Words on a line are joined by one space,
    and no line starts or ends with whitespace.
    A word longer than `width` is placed alone on its own line, unbroken.

    Returns the list of lines. Text with no words returns [].
    A width below 1 raises ValueError.
    """
    if width < 1:
        raise ValueError("width must be at least 1")
    lines = []
    current = ""
    for word in text.split():
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= width:
            current = current + " " + word
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines

