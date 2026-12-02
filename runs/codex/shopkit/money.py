def _decimal_int(digits):
    value = 0
    for start in range(0, len(digits), 1000):
        chunk = digits[start:start + 1000]
        value = value * (10 ** len(chunk)) + int(chunk)
    return value


def _decimal_string(value):
    if value == 0:
        return "0"
    chunks = []
    base = 10 ** 1000
    while value:
        value, remainder = divmod(value, base)
        chunks.append(str(remainder).zfill(1000) if value else str(remainder))
    return "".join(reversed(chunks))


def parse_price(text):
    """Convert a price such as '12.34', '5' or '0.5' to integer cents.

    Accepted: one or more digits, optionally followed by '.' and one or two
    digits. '0.5' is 50 cents. Surrounding whitespace is ignored.
    Anything else (a sign, three decimals, the empty string, '.5', '5.',
    '1e2') raises ValueError.
    The result must be exact for every accepted input, however large.
    """
    if not isinstance(text, str):
        raise ValueError("invalid price")
    text = text.strip()
    if not text:
        raise ValueError("invalid price")
    dot = text.find(".")
    if dot == -1:
        if not text.isascii() or not text.isdigit():
            raise ValueError("invalid price")
        return _decimal_int(text) * 100
    whole, frac = text[:dot], text[dot + 1:]
    if not whole or not frac or len(frac) > 2 or not whole.isascii() or not whole.isdigit():
        raise ValueError("invalid price")
    if not frac.isascii() or not frac.isdigit():
        raise ValueError("invalid price")
    return _decimal_int(whole) * 100 + int(frac.ljust(2, "0"))


def format_cents(cents):
    """Format integer cents as a decimal string.

    1234 -> '12.34', 5 -> '0.05', 0 -> '0.00', -5 -> '-0.05', -1234 -> '-12.34'.
    """
    sign = "-" if cents < 0 else ""
    value = abs(int(cents))
    return f"{sign}{_decimal_string(value // 100)}.{value % 100:02d}"
