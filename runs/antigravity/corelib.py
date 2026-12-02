"""corelib: small utilities. Each docstring is the specification."""

import heapq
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
    if not deps:
        return []

    in_degree = {}
    dependents = {}
    for node, dep_items in deps.items():
        if node not in in_degree:
            in_degree[node] = 0
            dependents[node] = []
        unique_deps = set(dep_items)
        for dep in unique_deps:
            if dep not in in_degree:
                in_degree[dep] = 0
                dependents[dep] = []
            dependents[dep].append(node)
            in_degree[node] += 1

    ready = [node for node, deg in in_degree.items() if deg == 0]
    heapq.heapify(ready)

    order = []
    while ready:
        node = heapq.heappop(ready)
        order.append(node)
        for nxt in dependents[node]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                heapq.heappush(ready, nxt)

    if len(order) != len(in_degree):
        raise CycleError("dependency graph contains a cycle")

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
    START = 0
    UNQUOTED = 1
    IN_QUOTES = 2
    AFTER_QUOTE = 3

    fields = []
    buf = []
    state = START

    for ch in line:
        if state == START:
            if ch == '"':
                state = IN_QUOTES
            elif ch == ",":
                fields.append("")
            else:
                buf.append(ch)
                state = UNQUOTED
        elif state == UNQUOTED:
            if ch == ",":
                fields.append("".join(buf))
                buf.clear()
                state = START
            elif ch == '"':
                raise ValueError("double quote inside unquoted field")
            else:
                buf.append(ch)
        elif state == IN_QUOTES:
            if ch == '"':
                state = AFTER_QUOTE
            else:
                buf.append(ch)
        else:  # AFTER_QUOTE
            if ch == '"':
                buf.append('"')
                state = IN_QUOTES
            elif ch == ",":
                fields.append("".join(buf))
                buf.clear()
                state = START
            else:
                raise ValueError("unexpected text after closing quote")

    if state == IN_QUOTES:
        raise ValueError("unterminated quoted field")

    fields.append("".join(buf))
    return fields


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
    def is_ascii_digit(ch):
        return "0" <= ch <= "9"

    def is_prerelease_char(ch):
        return (
            "0" <= ch <= "9"
            or "A" <= ch <= "Z"
            or "a" <= ch <= "z"
            or ch == "-"
        )

    def parse_uint(part):
        if not part or not all(is_ascii_digit(ch) for ch in part):
            raise ValueError(f"invalid integer component: {part!r}")
        if len(part) > 1 and part[0] == "0":
            raise ValueError(f"leading zero in numeric component: {part!r}")
        return int(part)

    def parse_version(v):
        if not isinstance(v, str):
            raise ValueError(f"version must be a str, got {type(v).__name__}")
        core, dash, pre = v.partition("-")
        core_parts = core.split(".")
        if len(core_parts) != 3:
            raise ValueError(f"invalid version core: {v!r}")
        major, minor, patch = (parse_uint(p) for p in core_parts)

        if not dash:
            return (major, minor, patch, 1, ())

        if not pre:
            raise ValueError(f"empty prerelease: {v!r}")

        pre_idents = []
        for ident in pre.split("."):
            if not ident:
                raise ValueError(f"empty prerelease identifier: {v!r}")
            if not all(is_prerelease_char(ch) for ch in ident):
                raise ValueError(f"invalid character in prerelease: {v!r}")
            if all(is_ascii_digit(ch) for ch in ident):
                if len(ident) > 1 and ident[0] == "0":
                    raise ValueError(f"leading zero in numeric prerelease identifier: {v!r}")
                pre_idents.append((0, int(ident)))
            else:
                pre_idents.append((1, ident))

        return (major, minor, patch, 0, tuple(pre_idents))

    ka, kb = parse_version(a), parse_version(b)
    if ka < kb:
        return -1
    if ka > kb:
        return 1
    return 0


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
        if (
            isinstance(capacity, bool)
            or not isinstance(capacity, (int, float))
            or math.isnan(capacity)
            or capacity <= 0
        ):
            raise ValueError("capacity must be a number above 0")
        if (
            isinstance(refill_per_second, bool)
            or not isinstance(refill_per_second, (int, float))
            or math.isnan(refill_per_second)
            or refill_per_second < 0
        ):
            raise ValueError("refill_per_second must be a number of at least 0")

        self.capacity = capacity
        self.rate = refill_per_second
        self.clock = clock
        self.tokens = float(capacity)
        self.last = clock()

    def allow(self, cost=1):
        if (
            isinstance(cost, bool)
            or not isinstance(cost, (int, float))
            or math.isnan(cost)
            or cost <= 0
        ):
            raise ValueError("cost must be a number above 0")

        now = self.clock()
        elapsed = now - self.last
        if elapsed > 0:
            if self.rate > 0:
                self.tokens = min(float(self.capacity), self.tokens + elapsed * self.rate)
            self.last = now

        if cost > self.capacity or self.tokens < cost:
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
    if isinstance(total_cents, bool) or not isinstance(total_cents, int) or total_cents < 0:
        raise ValueError("total_cents must be an int of at least 0")
    if not isinstance(weights, (list, tuple)) or len(weights) == 0:
        raise ValueError("weights must be a non-empty list of non-negative ints")
    for w in weights:
        if isinstance(w, bool) or not isinstance(w, int) or w < 0:
            raise ValueError("weights must contain only ints of at least 0")

    total_weight = sum(weights)
    if total_weight == 0:
        raise ValueError("weights must not all be zero")

    shares = []
    remainders = []
    for w in weights:
        q, r = divmod(total_cents * w, total_weight)
        shares.append(q)
        remainders.append(r)

    leftover = total_cents - sum(shares)
    if leftover > 0:
        order = sorted(range(len(weights)), key=lambda i: (-remainders[i], i))
        for i in order[:leftover]:
            shares[i] += 1

    return shares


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
    if isinstance(width, bool) or not isinstance(width, int) or width < 1:
        raise ValueError("width must be an int of at least 1")

    words = text.split()
    if not words:
        return []

    lines = []
    line_words = [words[0]]
    line_len = len(words[0])
    for word in words[1:]:
        if line_len + 1 + len(word) <= width:
            line_words.append(word)
            line_len += 1 + len(word)
        else:
            lines.append(" ".join(line_words))
            line_words = [word]
            line_len = len(word)
    lines.append(" ".join(line_words))
    return lines
