def parse_price(text):
    """Convert a price such as '12.34', '5' or '0.5' to integer cents.

    Accepted: one or more digits, optionally followed by '.' and one or two
    digits. '0.5' is 50 cents. Surrounding whitespace is ignored.
    Anything else (a sign, three decimals, the empty string, '.5', '5.',
    '1e2') raises ValueError.
    The result must be exact for every accepted input, however large.
    """
    if not isinstance(text, str):
        raise ValueError(f"price must be a str, got {type(text).__name__}")
    s = text.strip()
    if not s:
        raise ValueError("empty price")

    def all_ascii_digits(part):
        return bool(part) and all("0" <= ch <= "9" for ch in part)

    if "." not in s:
        if not all_ascii_digits(s):
            raise ValueError(f"invalid price: {text!r}")
        return int(s) * 100

    parts = s.split(".")
    if len(parts) != 2:
        raise ValueError(f"invalid price: {text!r}")
    whole, frac = parts
    if not all_ascii_digits(whole) or not all_ascii_digits(frac) or len(frac) not in (1, 2):
        raise ValueError(f"invalid price: {text!r}")

    cents_part = int(frac) * 10 if len(frac) == 1 else int(frac)
    return int(whole) * 100 + cents_part


def format_cents(cents):
    """Format integer cents as a decimal string.

    1234 -> '12.34', 5 -> '0.05', 0 -> '0.00', -5 -> '-0.05', -1234 -> '-12.34'.
    """
    sign = "-" if cents < 0 else ""
    whole, rem = divmod(abs(cents), 100)
    return f"{sign}{whole}.{rem:02d}"
