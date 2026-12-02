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
    s = text.strip()
    if not s or s[0] == "." or s[-1] == ".":
        raise ValueError("invalid price")
    if s.count(".") > 1:
        raise ValueError("invalid price")
    if "." in s:
        whole, frac = s.split(".")
        if not whole.isdigit() or not frac.isdigit() or not (1 <= len(frac) <= 2):
            raise ValueError("invalid price")
        if len(frac) == 1:
            frac += "0"
        return int(whole) * 100 + int(frac)
    if not s.isdigit():
        raise ValueError("invalid price")
    return int(s) * 100


def format_cents(cents):
    """Format integer cents as a decimal string.

    1234 -> '12.34', 5 -> '0.05', 0 -> '0.00', -5 -> '-0.05', -1234 -> '-12.34'.
    """
    if type(cents) is not int:
        raise ValueError("cents must be an int")
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"
