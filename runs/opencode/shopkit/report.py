from itertools import groupby

from .money import format_cents


def daily_report(orders):
    """Summarise orders per day.

    `orders` is a list of dicts with 'date' ('YYYY-MM-DD') and 'total_cents'
    (an int, negative for refunds), in any order.
    Returns one line per day, sorted by date, in this format:
        '2026-01-05: 3 orders, 123.45'
    The singular is '1 order'. The amount uses money.format_cents.
    An empty list returns []. `orders` must not be modified.
    """
    lines = []
    ordered = sorted(orders, key=lambda order: order["date"])
    for date, group in groupby(ordered, key=lambda order: order["date"]):
        group = list(group)
        total = sum(order["total_cents"] for order in group)
        noun = "order" if len(group) == 1 else "orders"
        lines.append(f"{date}: {len(group)} {noun}, {format_cents(total)}")
    return lines
