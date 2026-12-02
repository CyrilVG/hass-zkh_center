"""Pure calendar helpers; no Home Assistant dependency."""
from datetime import datetime
from zoneinfo import ZoneInfo

MOSCOW = ZoneInfo("Europe/Moscow")

def due(now, day, clock):
    return now.day == day and now.strftime("%H:%M:%S") >= (clock if len(clock) == 8 else clock + ":00")

def next_slot(now, day, clock, attempted_month=None):
    now = now.astimezone(MOSCOW)
    parts = [int(x) for x in clock.split(":")]
    hour, minute = parts[:2]
    second = parts[2] if len(parts) == 3 else 0
    candidate = datetime(now.year, now.month, day, hour, minute, second, tzinfo=MOSCOW)
    if attempted_month == now.strftime("%Y-%m") or now.day > day:
        year, month = now.year + (now.month == 12), now.month % 12 + 1
        candidate = datetime(year, month, day, hour, minute, second, tzinfo=MOSCOW)
    return candidate
