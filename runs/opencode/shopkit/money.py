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
    if not value:
        raise ValueError("empty price")
    if "." in value:
        whole, dot, fraction = value.partition(".")
        if not dot or not 1 <= len(fraction) <= 2:
            raise ValueError("invalid price")
    else:
        whole = value
        fraction = ""
    if not whole or not all("0" <= ch <= "9" for ch in whole):
        raise ValueError("invalid price")
    if fraction and not all("0" <= ch <= "9" for ch in fraction):
        raise ValueError("invalid price")
    return int(whole) * 100 + int(fraction.ljust(2, "0"))


def format_cents(cents):
    """Format integer cents as a decimal string.

    1234 -> '12.34', 5 -> '0.05', 0 -> '0.00', -5 -> '-0.05', -1234 -> '-12.34'.
    """
    if cents < 0:
        return "-" + format_cents(-cents)
    return f"{cents // 100}.{cents % 100:02d}"
