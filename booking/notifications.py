"""Oppretter varsler i utboksen og sender dem. Selve utsendingen skjer i send_pending."""
from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from .models import Notification
from .sms import get_backend
from config.notifications import notification_service


def _render(name, context):
    return render_to_string(f"booking/notifications/{name}", context).strip()


def _context(booking):
    return {
        "booking": booking,
        "salon": booking.salon,
        "stylist": booking.stylist,
        "service": booking.service,
        "start": timezone.localtime(booking.start),
        "booking_url": settings.SITE_URL + reverse("booking:confirmation", args=[booking.reference]),
        "calendar_url": settings.SITE_URL + reverse("booking:ics", args=[booking.reference]),
    }


def _email(booking, kind, recipient, subject, text_template, html_template=None, send_after=None):
    ctx = _context(booking)
    return Notification(
        booking=booking,
        kind=kind,
        channel=Notification.EMAIL,
        recipient=recipient,
        subject=subject,
        body=_render(text_template, ctx),
        html_body=_render(html_template, ctx) if html_template else "",
        send_after=send_after or timezone.now(),
    )


def _sms(booking, kind, template, send_after=None):
    return Notification(
        booking=booking,
        kind=kind,
        channel=Notification.SMS,
        recipient=booking.customer_phone,
        body=_render(template, _context(booking)),
        send_after=send_after or timezone.now(),
    )


def queue_confirmation(booking):
    local = timezone.localtime(booking.start)
    when = f"{local:%d.%m.%Y} kl. {local:%H:%M}"
    items = [
        _email(booking, "confirmation", booking.customer_email, f"Bekreftelse: {when} hos {booking.salon.name}",
               "confirmation.txt", "confirmation.html"),
        _sms(booking, "confirmation", "confirmation_sms.txt"),
        _email(booking, "salon_new_booking", booking.salon.email, f"Ny bestilling {booking.reference}: {when}",
               "salon_new_booking.txt"),
    ]
    Notification.objects.bulk_create(items)


def queue_reminder(booking):
    """Påminnelse som sendes morgenen dagen før."""
    when = timezone.localtime(booking.start)
    Notification.objects.bulk_create([
        _email(booking, "reminder", booking.customer_email, f"Påminnelse om timen din {when:%d.%m.%Y}", "reminder.txt"),
        _sms(booking, "reminder", "reminder_sms.txt"),
    ])


def queue_cancellation(booking):
    Notification.objects.bulk_create([
        _email(booking, "cancellation", booking.customer_email, "Timen din er avbestilt", "cancellation.txt"),
        _sms(booking, "cancellation", "cancellation_sms.txt"),
    ])


def send_pending(limit=100):
    """Sender køede varsler. Gir (sendt, feilet)."""
    sms_backend = None
    sent = failed = 0
    pending = Notification.objects.filter(status=Notification.QUEUED, send_after__lte=timezone.now())[:limit]
    
    for note in pending:
        try:
            if note.channel == Notification.EMAIL:
                # Bruk notification_service for e-post (SparkPost via requests)
                notification_service.send(
                    channel='email',
                    recipient=note.recipient,
                    subject=note.subject,
                    message=note.body,
                    html_body=note.html_body if note.html_body else None,
                )
            else:
                # Bruk eksisterende SMS-backend
                sms_backend = sms_backend or get_backend()
                sms_backend.send(note.recipient, note.body)
            
            note.status, note.sent_at = Notification.SENT, timezone.now()
            sent += 1
        except Exception as exc:  # leverandørfeil skal ikke stoppe resten av køen
            note.status, note.error = Notification.FAILED, str(exc)
            failed += 1
        
        note.save(update_fields=["status", "sent_at", "error"])
        
    return sent, failed