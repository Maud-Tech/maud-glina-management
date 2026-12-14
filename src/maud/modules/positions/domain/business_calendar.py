"""Calendário bancário BR ANBIMA usado como padrão do processamento."""

from datetime import date, timedelta


def _easter(year: int) -> date:
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    month_adjustment = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * month_adjustment) // 451
    month = (h + month_adjustment - 7 * m + 114) // 31
    day = (h + month_adjustment - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def anbima_holidays(year: int) -> frozenset[date]:
    easter = _easter(year)
    fixed = ((1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25))
    return frozenset(
        [date(year, month, day) for month, day in fixed]
        + [
            easter - timedelta(days=48),
            easter - timedelta(days=47),
            easter - timedelta(days=2),
            easter + timedelta(days=60),
        ]
    )


def is_business_day(day: date) -> bool:
    return day.weekday() < 5 and day not in anbima_holidays(day.year)


def business_days(start: date, target: date) -> tuple[date, ...]:
    result = []
    current = start
    while current <= target:
        if is_business_day(current):
            result.append(current)
        current += timedelta(days=1)
    return tuple(result)


def next_business_day(day: date) -> date:
    candidate = day + timedelta(days=1)
    while not is_business_day(candidate):
        candidate += timedelta(days=1)
    return candidate
