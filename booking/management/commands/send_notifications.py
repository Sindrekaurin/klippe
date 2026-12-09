from django.core.management.base import BaseCommand

from booking.notifications import send_pending


class Command(BaseCommand):
    help = "Sender køede e-poster og SMS. Kjør hvert minutt fra cron eller en planlagt jobb."

    def handle(self, *args, **options):
        sent, failed = send_pending()
        self.stdout.write(f"Sendt {sent}, feilet {failed}.")
