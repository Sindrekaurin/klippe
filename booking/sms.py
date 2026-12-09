"""SMS-backends. Konsollbackenden skriver meldingen til terminalen.

For ekte utsending lager du en klasse med metoden send(to, body) som kaller leverandørens API
og peker SMS_BACKEND mot den, for eksempel "booking.sms.MinLeverandorBackend".
"""
from django.conf import settings
from django.utils.module_loading import import_string


class ConsoleSMSBackend:
    def send(self, to, body):
        print(f"[SMS fra {settings.SMS_SENDER} til {to}]\n{body}\n")


def get_backend():
    return import_string(settings.SMS_BACKEND)()
