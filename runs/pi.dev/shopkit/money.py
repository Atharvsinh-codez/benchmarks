def parse_price(text):
    """Convert a price such as '12.34', '5' or '0.5' to integer cents.

    Accepted: one or more digits, optionally followed by '.' and one or two
    digits. '0.5' is 50 cents. Surrounding whitespace is ignored.
    Anything else (a sign, three decimals, the empty string, '.5', '5.',
    '1e2') raises ValueError.
    The result must be exact for every accepted input, however large.
    """
    if not isinstance(text, str):
        raise ValueError("price must be a string")
    whole, dot, fraction = text.strip().partition('.')
    if not whole or (dot and not 1 <= len(fraction) <= 2) or any(
        not '0' <= ch <= '9' for ch in whole + fraction
    ):
        raise ValueError("invalid price")
    # Parse in chunks to avoid the interpreter's integer-string digit limit.
    units = 0
    for i in range(0, len(whole), 18):
        chunk = whole[i:i + 18]
        units = units * 10 ** len(chunk) + int(chunk)
    return units * 100 + int(fraction.ljust(2, '0'))


def format_cents(cents):
    """Format integer cents as a decimal string.

    1234 -> '12.34', 5 -> '0.05', 0 -> '0.00', -5 -> '-0.05', -1234 -> '-12.34'.
    """
    units, remainder = divmod(abs(cents), 100)
    sign = '-' if cents < 0 else ''
    try:
        whole = str(units)
    except ValueError:  # Very large integers can exceed the conversion limit.
        chunks = []
        while units >= 10**18:
            units, chunk = divmod(units, 10**18)
            chunks.append(f'{chunk:018d}')
        whole = str(units) + ''.join(reversed(chunks))
    return f'{sign}{whole}.{remainder:02d}'
