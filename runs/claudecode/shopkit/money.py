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
    whole, dot, fraction = text.partition(".")
    if not whole.isascii() or not whole.isdigit():
        raise ValueError("invalid price")
    if dot:
        if not fraction.isascii() or not fraction.isdigit() or len(fraction) not in (1, 2):
            raise ValueError("invalid price")
    elif fraction:
        raise ValueError("invalid price")
    cents = (fraction + "00")[:2] if dot else "00"
    whole_value = 0
    for digit in whole:
        whole_value = whole_value * 10 + (ord(digit) - ord("0"))
    return whole_value * 100 + (ord(cents[0]) - ord("0")) * 10 + (ord(cents[1]) - ord("0"))


def format_cents(cents):
    """Format integer cents as a decimal string.

    1234 -> '12.34', 5 -> '0.05', 0 -> '0.00', -5 -> '-0.05', -1234 -> '-12.34'.
    """
    sign = "-" if cents < 0 else ""
    amount = abs(cents)
    return f"{sign}{amount // 100}.{amount % 100:02d}"
