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
    for depends_on in deps.values():
        nodes.update(depends_on)
    needed = {node: set(deps.get(node, ())) for node in nodes}
    remaining = set(nodes)
    done = set()
    order = []
    while remaining:
        ready = [node for node in remaining if needed[node] <= done]
        if not ready:
            raise CycleError("dependency cycle")
        nxt = min(ready)
        order.append(nxt)
        done.add(nxt)
        remaining.remove(nxt)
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
    n = len(line)
    while True:
        if i >= n:
            fields.append("")
            break
        if line[i] == '"':
            i += 1
            chars = []
            closed = False
            while i < n:
                if line[i] == '"':
                    if i + 1 < n and line[i + 1] == '"':
                        chars.append('"')
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                chars.append(line[i])
                i += 1
            if not closed:
                raise ValueError("unterminated quoted field")
            fields.append("".join(chars))
            if i >= n:
                break
            if line[i] != ",":
                raise ValueError("text after closing quote")
            i += 1
            if i == n:
                fields.append("")
                break
        else:
            chars = []
            while i < n and line[i] != ",":
                if line[i] == '"':
                    raise ValueError("quote in unquoted field")
                chars.append(line[i])
                i += 1
            fields.append("".join(chars))
            if i >= n:
                break
            i += 1
            if i == n:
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
    ka = _version_key(a)
    kb = _version_key(b)
    if ka < kb:
        return -1
    if ka > kb:
        return 1
    return 0


_IDENT_CHARS = set("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-")


def _version_key(value):
    if not isinstance(value, str) or isinstance(value, bool):
        raise ValueError("invalid version")
    if "-" in value:
        core, pre = value.split("-", 1)
    else:
        core, pre = value, None
    parts = core.split(".")
    if len(parts) != 3:
        raise ValueError("invalid version")
    numbers = []
    for part in parts:
        if not part.isdigit() or (len(part) > 1 and part[0] == "0"):
            raise ValueError("invalid version")
        numbers.append(int(part))
    if pre is None:
        # A release sorts above every prerelease of the same core.
        return (tuple(numbers), 1, ())
    idents = pre.split(".")
    parsed = []
    for ident in idents:
        if not ident or any(ch not in _IDENT_CHARS for ch in ident):
            raise ValueError("invalid version")
        if ident.isdigit():
            if len(ident) > 1 and ident[0] == "0":
                raise ValueError("invalid version")
            parsed.append((0, int(ident)))
        else:
            parsed.append((1, ident))
    return (tuple(numbers), 0, tuple(parsed))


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
        if not _is_real(capacity) or capacity <= 0:
            raise ValueError("capacity must be above 0")
        if not _is_real(refill_per_second) or refill_per_second < 0:
            raise ValueError("refill_per_second must be at least 0")
        self.capacity = capacity
        self.rate = refill_per_second
        self.clock = clock
        self.tokens = float(capacity)
        self.last = clock()

    def allow(self, cost=1):
        if not _is_real(cost) or cost <= 0:
            raise ValueError("cost must be above 0")
        now = self.clock()
        elapsed = now - self.last
        self.last = now
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
        if cost > self.capacity or self.tokens < cost:
            return False
        self.tokens -= cost
        return True


def _is_real(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and value not in (float("inf"), float("-inf"))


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
    if type(total_cents) is not int or total_cents < 0:
        raise ValueError("total_cents must be an int of at least 0")
    if type(weights) is not list or not weights:
        raise ValueError("weights must be a non-empty list")
    total_weight = 0
    for weight in weights:
        if type(weight) is not int or weight < 0:
            raise ValueError("weights must be ints of at least 0")
        total_weight += weight
    if total_weight == 0:
        raise ValueError("weights must not all be zero")
    shares = []
    remainders = []
    for index, weight in enumerate(weights):
        numerator = total_cents * weight
        shares.append(numerator // total_weight)
        remainders.append((numerator % total_weight, index))
    leftover = total_cents - sum(shares)
    order = sorted(range(len(weights)), key=lambda i: (-remainders[i][0], i))
    for index in order[:leftover]:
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
    if not _is_real(width) or width < 1:
        raise ValueError("width must be at least 1")
    words = text.split()
    if not words:
        return []
    lines = []
    current = []
    current_len = 0
    for word in words:
        word_len = len(word)
        if not current:
            current = [word]
            current_len = word_len
            continue
        if current_len + 1 + word_len <= width:
            current.append(word)
            current_len += 1 + word_len
        else:
            lines.append(" ".join(current))
            current = [word]
            current_len = word_len
    lines.append(" ".join(current))
    return lines
