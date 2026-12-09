import time
import traceback

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone


class Command(BaseCommand):
    help = (
        "Kjører i bakgrunnen: sender varsler hvert minutt og legger påminnelser i køen en gang om dagen. "
        "Brukes som startkommando i en egen tjeneste på Railway."
    )

    def add_arguments(self, parser):
        parser.add_argument("--interval", type=int, default=60, help="Sekunder mellom hver runde.")
        parser.add_argument("--reminder-hour", type=int, default=17, help="Klokketime (Oslo) for påminnelser.")
        parser.add_argument("--once", action="store_true", help="Kjør én runde og avslutt (til testing).")

    def handle(self, *args, **options):
        last_reminder_day = None
        while True:
            now = timezone.localtime()
            try:
                if now.hour >= options["reminder_hour"] and last_reminder_day != now.date():
                    call_command("queue_reminders")
                    last_reminder_day = now.date()
                call_command("send_notifications")
            except Exception:
                traceback.print_exc()
            if options["once"]:
                return
            time.sleep(options["interval"])
