import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = (
        "Oppretter en administrator fra DJANGO_SUPERUSER_USERNAME, DJANGO_SUPERUSER_EMAIL og "
        "DJANGO_SUPERUSER_PASSWORD. Gjør ingenting hvis variablene mangler eller brukeren finnes."
    )

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME", "")
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "")
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "")
        if not username or not password:
            self.stdout.write("Ingen administrator opprettet (DJANGO_SUPERUSER_* er ikke satt).")
            return
        User = get_user_model()
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"Administratoren {username} finnes allerede.")
            return
        User.objects.create_superuser(username=username, email=email, password=password)
        self.stdout.write(self.style.SUCCESS(f"Administratoren {username} er opprettet."))
