"""Beregning av ledige tider på halvtimenivå.

En tid er ledig når alle halvtimene den dekker ligger innenfor frisørens arbeidstid,
ikke er opptatt av en annen bestilling og ikke ligger i fravær.
"""
from collections import defaultdict
from datetime import datetime, time, timedelta

from django.utils import timezone

from .models import SLOT_MINUTES, Booking

STEP = timedelta(minutes=SLOT_MINUTES)


def _aware(day, clock):
    return timezone.make_aware(datetime.combine(day, clock))


def slots_for_range(stylist, minutes, first_day, last_day, now=None):
    """Gir {dato: [starttidspunkt, ...]} for hver dag i intervallet."""
    now = now or timezone.now()
    earliest = now + timedelta(hours=stylist.salon.min_notice_hours)
    needed = max(1, minutes // SLOT_MINUTES)

    hours = defaultdict(list)
    for wh in stylist.working_hours.all():
        hours[wh.weekday].append(wh)
    time_off = list(stylist.time_off.filter(start_date__lte=last_day, end_date__gte=first_day))
    busy = list(
        Booking.objects.blocking(now)
        .filter(
            stylist=stylist,
            start__lt=_aware(last_day + timedelta(days=1), time.min),
            end__gt=_aware(first_day, time.min),
        )
        .values_list("start", "end")
    )

    result = {}
    day = first_day
    while day <= last_day:
        result[day] = _slots_for_day(day, hours[day.weekday()], time_off, busy, earliest, needed)
        day += timedelta(days=1)
    return result


def _slots_for_day(day, windows, time_off, busy, earliest, needed):
    if any(t.start_date <= day <= t.end_date for t in time_off):
        return []

    cells = []
    for window in sorted(windows, key=lambda w: w.start):
        cursor, end = _aware(day, window.start), _aware(day, window.end)
        while cursor + STEP <= end:
            cells.append(cursor)
            cursor += STEP

    free = {
        cell
        for cell in cells
        if not any(b_start < cell + STEP and b_end > cell for b_start, b_end in busy)
    }
    starts = []
    for cell in cells:
        if cell < earliest:
            continue
        if all(cell + STEP * i in free for i in range(needed)):
            starts.append(cell)
    return starts


def first_available(stylist, minutes, now=None):
    today = timezone.localdate()
    last_day = today + timedelta(days=stylist.salon.booking_window_days)
    slots = slots_for_range(stylist, minutes, today, last_day, now)
    for day in sorted(slots):
        if slots[day]:
            return slots[day][0]
    return None
