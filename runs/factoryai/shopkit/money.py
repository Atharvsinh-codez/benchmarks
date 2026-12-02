import re


_PRICE = re.compile(r"(\d+)(?:\.(\d{1,2}))?")
_CHUNK_BASE = 10 ** 18


def parse_price(text):
    """Convert a price such as '12.34', '5' or '0.5' to integer cents.

    Accepted: one or more digits, optionally followed by '.' and one or two
    digits. '0.5' is 50 cents. Surrounding whitespace is ignored.
    Anything else (a sign, three decimals, the empty string, '.5', '5.',
    '1e2') raises ValueError.
    The result must be exact for every accepted input, however large.
    """
    match = _PRICE.fullmatch(text.strip()) if isinstance(text, str) else None
    if match is None:
        raise ValueError("invalid price")
    whole, fraction = match.groups()
    # Small conversions also work when Python limits decimal int conversions.
    head = len(whole) % 18
    dollars = int(whole[:head] or "0")
    for i in range(head, len(whole), 18):
        dollars = dollars * _CHUNK_BASE + int(whole[i:i + 18])
    return dollars * 100 + int((fraction or "").ljust(2, "0"))


def format_cents(cents):
    """Format integer cents as a decimal string.

    1234 -> '12.34', 5 -> '0.05', 0 -> '0.00', -5 -> '-0.05', -1234 -> '-12.34'.
    """
    whole, fraction = divmod(abs(cents), 100)
    try:
        digits = str(whole)
    except ValueError:  # The integer exceeds Python's conversion digit limit.
        chunks = []
        while whole >= _CHUNK_BASE:
            whole, chunk = divmod(whole, _CHUNK_BASE)
            chunks.append(f"{chunk:018d}")
        chunks.append(str(whole))
        digits = "".join(reversed(chunks))
    sign = "-" if cents < 0 else ""
    return f"{sign}{digits}.{fraction:02d}"
