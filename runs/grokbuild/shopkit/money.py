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
    s = text.strip()
    if not s or s[0] < "0" or s[0] > "9":
        raise ValueError("invalid price")
    i = 0
    n = len(s)
    while i < n and "0" <= s[i] <= "9":
        i += 1
    whole = s[:i]
    if i == n:
        return int(whole) * 100
    if s[i] != "." or i + 1 >= n:
        raise ValueError("invalid price")
    frac = s[i + 1 :]
    if not (1 <= len(frac) <= 2) or any(c < "0" or c > "9" for c in frac):
        raise ValueError("invalid price")
    if len(frac) == 1:
        return int(whole) * 100 + int(frac) * 10
    return int(whole) * 100 + int(frac)


def format_cents(cents):
    """Format integer cents as a decimal string.

    1234 -> '12.34', 5 -> '0.05', 0 -> '0.00', -5 -> '-0.05', -1234 -> '-12.34'.
    """
    if cents < 0:
        sign = "-"
        cents = -cents
    else:
        sign = ""
    return f"{sign}{cents // 100}.{cents % 100:02d}"
