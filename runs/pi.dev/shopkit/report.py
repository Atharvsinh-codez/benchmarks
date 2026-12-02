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
    days = {}
    for order in orders:
        date = order['date']
        count, total = days.get(date, (0, 0))
        days[date] = count + 1, total + order['total_cents']
    lines = []
    for date, (count, total) in sorted(days.items()):
        label = 'order' if count == 1 else 'orders'
        lines.append(f'{date}: {count} {label}, {format_cents(total)}')
    return lines
