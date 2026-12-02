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
    nodes = set(deps)
    for values in deps.values():
        nodes.update(values)
    depends = {node: set(deps.get(node, ())) for node in nodes}

    order = []
    done = set()
    remaining = set(nodes)
    while remaining:
        ready = [node for node in remaining if depends[node] <= done]
        if not ready:
            raise CycleError("dependencies contain a cycle")
        node = min(ready)
        order.append(node)
        done.add(node)
        remaining.remove(node)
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
    length = len(line)
    i = 0
    while True:
        if i < length and line[i] == '"':
            i += 1
            parts = []
            while True:
                if i >= length:
                    raise ValueError("unterminated quoted field")
                ch = line[i]
                if ch == '"':
                    if i + 1 < length and line[i + 1] == '"':
                        parts.append('"')
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    parts.append(ch)
                    i += 1
            if i < length and line[i] != ",":
                raise ValueError("text after closing quote")
            fields.append("".join(parts))
            if i >= length:
                break
            i += 1
            if i >= length:
                fields.append("")
                break
        else:
            start = i
            while i < length and line[i] != ",":
                if line[i] == '"':
                    raise ValueError("double quote in unquoted field")
                i += 1
            fields.append(line[start:i])
            if i >= length:
                break
            i += 1
            if i >= length:
                fields.append("")
                break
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
    def is_digits(text):
        return bool(text) and all("0" <= ch <= "9" for ch in text)

    def parse(v):
        if not isinstance(v, str):
            raise ValueError("version must be a string")
        core, separator, prerelease = v.partition("-")
        parts = core.split(".")
        if len(parts) != 3:
            raise ValueError("version must have three numeric parts")
        numbers = []
        for part in parts:
            if not is_digits(part):
                raise ValueError("version parts must be decimal integers")
            if len(part) > 1 and part[0] == "0":
                raise ValueError("version parts must not have leading zeros")
            numbers.append(int(part))
        if not separator:
            return tuple(numbers), None
        raw_identifiers = prerelease.split(".")
        identifiers = []
        for identifier in raw_identifiers:
            if not identifier:
                raise ValueError("empty prerelease identifier")
            for ch in identifier:
                if not ("0" <= ch <= "9" or "A" <= ch <= "Z"
                        or "a" <= ch <= "z" or ch == "-"):
                    raise ValueError("invalid prerelease identifier")
            if is_digits(identifier):
                if len(identifier) > 1 and identifier[0] == "0":
                    raise ValueError("numeric prerelease identifier has a leading zero")
                identifiers.append((0, int(identifier)))
            else:
                identifiers.append((1, identifier))
        return tuple(numbers), identifiers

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
    for left, right in zip(pre_a, pre_b):
        if left != right:
            return -1 if left < right else 1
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
        try:
            capacity_ok = capacity > 0
        except TypeError:
            raise ValueError("capacity must be a number above 0") from None
        if not capacity_ok:
            raise ValueError("capacity must be above 0")
        try:
            rate_ok = refill_per_second >= 0
        except TypeError:
            raise ValueError("refill rate must be a number") from None
        if not rate_ok:
            raise ValueError("refill rate must not be negative")
        self.capacity = capacity
        self.rate = refill_per_second
        self.clock = clock
        self.tokens = capacity
        self.last = clock()

    def allow(self, cost=1):
        try:
            cost_ok = cost > 0
        except TypeError:
            raise ValueError("cost must be a number above 0") from None
        if not cost_ok:
            raise ValueError("cost must be above 0")

        now = self.clock()
        self.tokens = min(
            self.capacity,
            self.tokens + (now - self.last) * self.rate,
        )
        self.last = now

        if cost > self.capacity:
            return False
        if self.tokens >= cost:
            self.tokens -= cost
            return True
        return False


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
    if not isinstance(total_cents, int) or isinstance(total_cents, bool):
        raise ValueError("total_cents must be an int")
    if total_cents < 0:
        raise ValueError("total_cents must not be negative")
    if not isinstance(weights, list) or not weights:
        raise ValueError("weights must be a non-empty list")
    for weight in weights:
        if not isinstance(weight, int) or isinstance(weight, bool) or weight < 0:
            raise ValueError("weights must be non-negative ints")
    total_weight = sum(weights)
    if total_weight == 0:
        raise ValueError("weights must not all be zero")

    shares = []
    remainders = []
    for weight in weights:
        share, remainder = divmod(total_cents * weight, total_weight)
        shares.append(share)
        remainders.append(remainder)

    leftover = total_cents - sum(shares)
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
    if not isinstance(width, int) or isinstance(width, bool):
        raise ValueError("width must be an int")
    if width < 1:
        raise ValueError("width must be at least 1")

    lines = []
    current = ""
    for word in text.split():
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= width:
            current += " " + word
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines
