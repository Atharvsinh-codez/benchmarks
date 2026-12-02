"""corelib: small utilities. Each docstring is the specification."""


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
    remaining = {node: set(required) for node, required in deps.items()}
    for required in deps.values():
        for node in required:
            remaining.setdefault(node, set())

    order = []
    emitted = set()
    while remaining:
        ready = [
            node for node, required in remaining.items()
            if required <= emitted
        ]
        if not ready:
            raise CycleError("dependencies contain a cycle")

        node = min(ready)
        order.append(node)
        emitted.add(node)
        del remaining[node]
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
    current = []
    in_quotes = False
    closed_quote = False
    at_field_start = True
    i = 0

    while i < len(line):
        ch = line[i]
        if in_quotes:
            if ch == '"':
                if i + 1 < len(line) and line[i + 1] == '"':
                    current.append('"')
                    i += 1
                else:
                    in_quotes = False
                    closed_quote = True
            else:
                current.append(ch)
        elif closed_quote:
            if ch != ",":
                raise ValueError("text after closing quote")
            fields.append("".join(current))
            current = []
            closed_quote = False
            at_field_start = True
        elif at_field_start and ch == '"':
            in_quotes = True
            at_field_start = False
        elif ch == ",":
            fields.append("".join(current))
            current = []
            at_field_start = True
        elif ch == '"':
            raise ValueError("quote inside unquoted field")
        else:
            current.append(ch)
            at_field_start = False
        i += 1

    if in_quotes:
        raise ValueError("unterminated quoted field")
    fields.append("".join(current))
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
    def parse(v):
        if not isinstance(v, str):
            raise ValueError("version must be a string")
        core, separator, prerelease = v.partition("-")
        parts = core.split(".")
        if len(parts) != 3:
            raise ValueError("version must have three numeric components")

        numbers = []
        for part in parts:
            if not part or not part.isascii() or not part.isdigit():
                raise ValueError("invalid numeric version component")
            if len(part) > 1 and part[0] == "0":
                raise ValueError("leading zeros are not allowed")
            numbers.append(int(part))

        identifiers = None
        if separator:
            raw_ids = prerelease.split(".")
            if any(not identifier for identifier in raw_ids):
                raise ValueError("empty prerelease identifier")
            identifiers = []
            for identifier in raw_ids:
                if any(not (ch.isascii() and (ch.isalnum() or ch == "-")) for ch in identifier):
                    raise ValueError("invalid prerelease identifier")
                if identifier.isascii() and identifier.isdigit():
                    if len(identifier) > 1 and identifier[0] == "0":
                        raise ValueError("leading zeros in numeric prerelease identifier")
                    identifiers.append((0, int(identifier)))
                else:
                    identifiers.append((1, identifier))
        return tuple(numbers), identifiers

    core_a, pre_a = parse(a)
    core_b, pre_b = parse(b)
    if core_a != core_b:
        return -1 if core_a < core_b else 1
    if pre_a is None or pre_b is None:
        if pre_a is pre_b:
            return 0
        return 1 if pre_a is None else -1
    return (pre_a > pre_b) - (pre_a < pre_b)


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
        if not isinstance(capacity, (int, float)) or isinstance(capacity, bool) or capacity != capacity or capacity <= 0:
            raise ValueError("capacity must be above 0")
        if not isinstance(refill_per_second, (int, float)) or isinstance(refill_per_second, bool) or refill_per_second < 0:
            raise ValueError("refill_per_second must be at least 0")
        self.capacity = capacity
        self.rate = refill_per_second
        self.clock = clock
        self.tokens = capacity
        self.last = clock()

    def allow(self, cost=1):
        if not isinstance(cost, (int, float)) or isinstance(cost, bool) or cost <= 0:
            raise ValueError("cost must be above 0")

        now = self.clock()
        elapsed = now - self.last
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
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
    if not isinstance(total_cents, int) or isinstance(total_cents, bool) or total_cents < 0:
        raise ValueError("total_cents must be a non-negative int")
    if not isinstance(weights, list) or not weights:
        raise ValueError("weights must be a non-empty list")
    if any(not isinstance(weight, int) or isinstance(weight, bool) or weight < 0 for weight in weights):
        raise ValueError("weights must be non-negative ints")

    total_weight = sum(weights)
    if total_weight == 0:
        raise ValueError("weights must not all be zero")

    shares = [(total_cents * weight) // total_weight for weight in weights]
    remainders = [(total_cents * weight) % total_weight for weight in weights]
    leftover = total_cents - sum(shares)
    for index in sorted(range(len(weights)), key=lambda i: (-remainders[i], i))[:leftover]:
        shares[index] += 1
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

    words = text.split()
    if not words:
        return []

    lines = []
    current = words[0]
    for word in words[1:]:
        if len(current) + 1 + len(word) <= width:
            current += " " + word
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines
