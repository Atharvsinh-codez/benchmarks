"""corelib: small utilities. Each docstring is the specification."""

import re
from decimal import Decimal
from fractions import Fraction
from heapq import heapify, heappop, heappush
from math import isfinite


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
    remaining = dict.fromkeys(deps, 0)
    dependents = {}
    for node, prereqs in deps.items():
        for prereq in set(prereqs):
            remaining.setdefault(prereq, 0)
            remaining[node] += 1
            dependents.setdefault(prereq, []).append(node)

    ready = [node for node, count in remaining.items() if not count]
    heapify(ready)
    order = []
    while ready:
        node = heappop(ready)
        order.append(node)
        for dependent in dependents.get(node, ()):
            remaining[dependent] -= 1
            if not remaining[dependent]:
                heappush(ready, dependent)
    if len(order) != len(remaining):
        raise CycleError("dependency cycle")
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
    fields = []
    i, end = 0, len(line)
    while True:
        if i < end and line[i] == '"':
            i += 1
            parts = []
            while True:
                quote = line.find('"', i)
                if quote < 0:
                    raise ValueError("unterminated quoted field")
                parts.append(line[i:quote])
                i = quote + 1
                if i == end or line[i] != '"':
                    break
                parts.append('"')
                i += 1
            if i < end and line[i] != ",":
                raise ValueError("text after closing quote")
            fields.append("".join(parts))
        else:
            comma = line.find(",", i)
            stop = end if comma == -1 else comma
            field = line[i:stop]
            if '"' in field:
                raise ValueError("quote inside unquoted field")
            fields.append(field)
            i = stop
        if i == end:
            return fields
        i += 1


_VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?")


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
    def key(v):
        match = _VERSION.fullmatch(v) if isinstance(v, str) else None
        if match is None:
            raise ValueError("invalid version")
        major, minor, patch, pre = match.groups()
        # With no leading zeros, length and then lexicographic order gives
        # numeric order without a limit on the size of a component.
        core = tuple((len(part), part) for part in (major, minor, patch))
        identifiers = []
        if pre is not None:
            for part in pre.split("."):
                if part.isdigit():
                    if len(part) > 1 and part[0] == "0":
                        raise ValueError("leading zero in numeric prerelease")
                    identifiers.append((0, len(part), part))
                else:
                    identifiers.append((1, 0, part))
        return core, pre is None, identifiers

    ka, kb = key(a), key(b)
    return (ka > kb) - (ka < kb)


def _require_minimum(value, minimum, inclusive, name):
    try:
        valid = value >= minimum if inclusive else value > minimum
        if isinstance(value, float):
            valid = valid and isfinite(value)
        elif isinstance(value, Decimal):
            valid = valid and value.is_finite()
    except (TypeError, ArithmeticError):
        valid = False
    if not valid:
        raise ValueError(f"invalid {name}")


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
        _require_minimum(capacity, 0, False, "capacity")
        _require_minimum(refill_per_second, 0, True, "refill rate")
        self.capacity = capacity
        self.rate = refill_per_second
        self.clock = clock
        self.tokens = capacity
        self.last = clock()

    def allow(self, cost=1):
        _require_minimum(cost, 0, False, "cost")
        now = self.clock()
        if now != self.last and self.rate:
            elapsed = now - self.last
            try:
                filled = self.tokens + elapsed * self.rate
            except (TypeError, OverflowError):
                # Decimal does not mix with binary floats, and conversion to
                # float can overflow for an otherwise valid integer rate.
                filled = Fraction(self.tokens) + Fraction(elapsed) * Fraction(self.rate)
            self.tokens = min(self.capacity, filled)
        self.last = now
        if cost > self.capacity or cost > self.tokens:
            return False
        try:
            self.tokens -= cost
        except (TypeError, OverflowError):
            self.tokens = Fraction(self.tokens) - Fraction(cost)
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
    if type(total_cents) is bool or not isinstance(total_cents, int) or total_cents < 0:
        raise ValueError("total_cents must be a nonnegative integer")
    if (not isinstance(weights, list) or not weights
            or any(type(w) is bool or not isinstance(w, int) or w < 0 for w in weights)):
        raise ValueError("weights must be a nonempty list of nonnegative integers")
    total_weight = sum(weights)
    if not total_weight:
        raise ValueError("weights must not all be zero")
    shares, remainders = [], []
    for weight in weights:
        share, remainder = divmod(total_cents * weight, total_weight)
        shares.append(share)
        remainders.append(remainder)
    leftover = total_cents - sum(shares)
    if leftover:
        ranked = sorted(range(len(weights)), key=remainders.__getitem__, reverse=True)
        for i in ranked[:leftover]:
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
    if width < 1:
        raise ValueError("width must be at least 1")
    lines, current = [], []
    length = 0
    for word in text.split():
        if current and length + 1 + len(word) > width:
            lines.append(" ".join(current))
            current = []
            length = 0
        length += bool(current) + len(word)
        current.append(word)
    if current:
        lines.append(" ".join(current))
    return lines
