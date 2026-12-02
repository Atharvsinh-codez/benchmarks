"""corelib: small utilities. Each docstring is the specification."""


from heapq import heapify, heappop, heappush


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
    pending = {}
    dependents = {}
    for node, requirements in deps.items():
        unique = set(requirements)
        pending[node] = len(unique)
        for prerequisite in unique:
            pending.setdefault(prerequisite, 0)
            dependents.setdefault(prerequisite, []).append(node)

    ready = [node for node, count in pending.items() if count == 0]
    heapify(ready)
    order = []
    while ready:
        node = heappop(ready)
        order.append(node)
        for dependent in dependents.get(node, ()):
            pending[dependent] -= 1
            if pending[dependent] == 0:
                heappush(ready, dependent)
    if len(order) != len(pending):
        raise CycleError("dependencies contain a cycle")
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
    i = 0
    end = len(line)
    while True:
        if i < end and line[i] == '"':
            i += 1
            pieces = []
            while True:
                quote = line.find('"', i)
                if quote < 0:
                    raise ValueError("unterminated quoted field")
                pieces.append(line[i:quote])
                i = quote + 1
                if i == end or line[i] != '"':
                    break
                pieces.append('"')
                i += 1
            if i < end and line[i] != ',':
                raise ValueError("text after closing quote")
            fields.append(''.join(pieces))
        else:
            comma = line.find(',', i)
            stop = end if comma < 0 else comma
            field = line[i:stop]
            if '"' in field:
                raise ValueError("quote in unquoted field")
            fields.append(field)
            i = stop
        if i == end:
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
    def numeric(part):
        return bool(part) and all('0' <= ch <= '9' for ch in part)

    def number_key(part):
        if len(part) > 1 and part[0] == '0':
            raise ValueError("leading zero in version number")
        # Canonical digits compare numerically by length, then lexically.
        return len(part), part

    def key(v):
        if not isinstance(v, str):
            raise ValueError("version must be a string")
        core, separator, pre = v.partition('-')
        parts = core.split('.')
        if len(parts) != 3 or not all(map(numeric, parts)):
            raise ValueError("expected MAJOR.MINOR.PATCH")
        identifiers = []
        if separator:
            for part in pre.split('.'):
                if numeric(part):
                    identifiers.append((0, number_key(part)))
                elif part and all(ch == '-' or ch.isascii() and ch.isalnum() for ch in part):
                    identifiers.append((1, part))
                else:
                    raise ValueError("invalid prerelease identifier")
        return tuple(map(number_key, parts)), not separator, identifiers

    ka, kb = key(a), key(b)
    return (ka > kb) - (ka < kb)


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
        try:
            valid = capacity > 0 and refill_per_second >= 0
        except (TypeError, ArithmeticError):
            valid = False
        if not valid:
            raise ValueError("capacity must be positive and refill rate nonnegative")
        self.capacity = capacity
        self.rate = refill_per_second
        self.clock = clock
        self.tokens = capacity
        self.last = clock()

    def allow(self, cost=1):
        try:
            valid = cost > 0
        except (TypeError, ArithmeticError):
            valid = False
        if not valid:
            raise ValueError("cost must be positive")
        now = self.clock()
        elapsed = now - self.last
        if elapsed and self.rate and self.tokens < self.capacity:
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
        self.last = now
        if cost > self.capacity or cost > self.tokens:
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
    if not isinstance(total_cents, int) or total_cents < 0:
        raise ValueError("total_cents must be a nonnegative integer")
    if not isinstance(weights, list) or not weights or any(
        not isinstance(w, int) or w < 0 for w in weights
    ):
        raise ValueError("weights must be a nonempty list of nonnegative integers")
    total_weight = sum(weights)
    if total_weight == 0:
        raise ValueError("at least one weight must be positive")
    result = []
    remainders = []
    for weight in weights:
        share, remainder = divmod(total_cents * weight, total_weight)
        result.append(share)
        remainders.append(remainder)
    left = total_cents - sum(result)
    if left:
        for i in sorted(range(len(result)), key=remainders.__getitem__, reverse=True)[:left]:
            result[i] += 1
    return result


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
        raise ValueError("width must be at least one")
    lines = []
    current = []
    size = 0
    for word in text.split():
        if current and size + 1 + len(word) > width:
            lines.append(' '.join(current))
            current = []
            size = 0
        size += len(word) + bool(current)
        current.append(word)
    if current:
        lines.append(' '.join(current))
    return lines
