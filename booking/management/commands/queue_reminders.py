from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from booking.models import Booking
from booking.notifications import queue_reminder


class Command(BaseCommand):
    help = "Legger påminnelser i utboksen for bestillinger som starter i morgen. Kjør en gang om dagen."

    def handle(self, *args, **options):
        tomorrow = timezone.localdate() + timedelta(days=1)
        start = timezone.make_aware(datetime.combine(tomorrow, time.min))
        end = start + timedelta(days=1)
        bookings = Booking.objects.filter(status=Booking.CONFIRMED, start__gte=start, start__lt=end).exclude(
            notifications__kind="reminder"
        )
        count = 0
        for booking in bookings:
            queue_reminder(booking)
            count += 1
        self.stdout.write(f"La {count} påminnelse(r) i køen.")
