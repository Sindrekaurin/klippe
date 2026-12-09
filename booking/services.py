"""Forretningslogikk for bestilling: reservere tid, bekrefte etter betaling og avbestille."""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .availability import slots_for_range
from .models import Booking, Stylist, StylistService
from .notifications import queue_cancellation, queue_confirmation


class SlotUnavailable(Exception):
    """Tiden er tatt eller finnes ikke lenger."""


class HoldExpired(Exception):
    """Reservasjonen gikk ut før betalingen ble fullført."""


def expire_stale_holds():
    Booking.objects.filter(status=Booking.RESERVED, expires_at__lte=timezone.now()).update(status=Booking.EXPIRED)


@transaction.atomic
def reserve_slot(service, stylist, start):
    """Holder av en tid i salongens reservasjonstid. `start` er et timezone-aware tidspunkt."""
    expire_stale_holds()
    stylist = Stylist.objects.select_for_update().select_related("salon").get(pk=stylist.pk)
    offer = StylistService.objects.select_related("service").get(stylist=stylist, service=service)
    minutes = offer.effective_minutes

    day = timezone.localtime(start).date()
    if start not in slots_for_range(stylist, minutes, day, day)[day]:
        raise SlotUnavailable()

    now = timezone.now()
    return Booking.objects.create(
        salon=stylist.salon,
        stylist=stylist,
        service=service,
        start=start,
        end=start + timedelta(minutes=minutes),
        duration_minutes=minutes,
        price_nok=offer.effective_price,
        expires_at=now + timedelta(minutes=stylist.salon.hold_minutes),
    )


@transaction.atomic
def confirm_booking(booking, provider_name, payment_reference):
    """Kalles når betalingen er godkjent. Bekrefter bestillingen og legger varsler i utboksen."""
    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    if booking.status == Booking.CONFIRMED:
        return booking
    if booking.status != Booking.RESERVED or booking.expires_at <= timezone.now():
        raise HoldExpired()

    booking.status = Booking.CONFIRMED
    booking.payment_status = Booking.PAID
    booking.payment_provider = provider_name
    booking.payment_reference = payment_reference
    booking.paid_at = timezone.now()
    booking.save()
    queue_confirmation(booking)
    return booking


@transaction.atomic
def cancel_booking(booking):
    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    if booking.status in (Booking.CANCELLED, Booking.EXPIRED):
        return booking
    was_paid = booking.payment_status == Booking.PAID
    booking.status = Booking.CANCELLED
    if was_paid:
        booking.payment_status = Booking.REFUND_DUE
    booking.save()
    if was_paid:
        queue_cancellation(booking)
    return booking
