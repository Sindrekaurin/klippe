"""Betalingsleverandører.

Demoen bruker MockProvider som godkjenner alt uten å ta imot kortdata. For ekte betaling lager du
en ny klasse med samme grensesnitt (for eksempel for Vipps eller Stripe) og peker PAYMENT_PROVIDER
i miljøvariablene mot den. Ved ekte betaling bør reservasjonen forlenges mens kunden er hos leverandøren.
"""
import secrets
from dataclasses import dataclass

from django.conf import settings


@dataclass
class PaymentResult:
    success: bool
    reference: str = ""
    message: str = ""


class MockProvider:
    name = "mock"
    methods = [("vipps", "Vipps"), ("card", "Betalingskort")]

    def charge(self, booking, method):
        return PaymentResult(success=True, reference=f"MOCK-{secrets.token_hex(4).upper()}")


PROVIDERS = {"mock": MockProvider}


def get_provider():
    return PROVIDERS[settings.PAYMENT_PROVIDER]()
