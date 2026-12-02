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
    totals = {}
    counts = {}
    for order in orders:
        date = order["date"]
        if date not in totals:
            totals[date] = 0
            counts[date] = 0
        totals[date] += order["total_cents"]
        counts[date] += 1
    lines = []
    for date in sorted(totals):
        count = counts[date]
        noun = "order" if count == 1 else "orders"
        lines.append(f"{date}: {count} {noun}, {format_cents(totals[date])}")
    return lines
