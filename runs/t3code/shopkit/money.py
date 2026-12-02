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
    value = text.strip()
    parts = value.split(".")
    if len(parts) == 1:
        digits = parts[0]
        if not digits or not digits.isdigit():
            raise ValueError("invalid price")
        return int(digits) * 100
    if len(parts) != 2:
        raise ValueError("invalid price")
    whole, fractional = parts
    if not whole or not whole.isdigit():
        raise ValueError("invalid price")
    if not fractional or len(fractional) > 2 or not fractional.isdigit():
        raise ValueError("invalid price")
    return int(whole) * 100 + int(fractional.ljust(2, "0"))


def format_cents(cents):
    """Format integer cents as a decimal string.

    1234 -> '12.34', 5 -> '0.05', 0 -> '0.00', -5 -> '-0.05', -1234 -> '-12.34'.
    """
    sign = "-" if cents < 0 else ""
    magnitude = abs(cents)
    return f"{sign}{magnitude // 100}.{magnitude % 100:02d}"
