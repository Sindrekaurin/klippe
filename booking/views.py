from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .availability import first_available, slots_for_range
from .forms import CustomerForm, PaymentForm
from .models import Booking, Salon, Service, Stylist, StylistService
from .payments import get_provider
from .services import HoldExpired, SlotUnavailable, confirm_booking, reserve_slot

STEPS = ["Behandling", "Frisør", "Tid", "Opplysninger", "Betaling"]


def home(request):
    salons = list(Salon.objects.filter(active=True))
    #if len(salons) == 1:
    #    return redirect("booking:salon", slug=salons[0].slug)
    return render(request, "booking/home.html", {"salons": salons})


def salon_detail(request, slug):
    salon = get_object_or_404(Salon, slug=slug, active=True)
    services = (
        Service.objects.filter(salon=salon, active=True, offers__stylist__active=True)
        .distinct()
        .order_by("category_order", "category", "sort_order", "name")
    )
    categories = {}
    for service in services:
        categories.setdefault(service.category, []).append(service)
    stylists = salon.stylists.filter(active=True)
    return render(request, "booking/salon.html", {
        "salon": salon,
        "categories": categories,
        "stylists": stylists,
    })


def choose_stylist(request, slug, service_id):
    salon = get_object_or_404(Salon, slug=slug, active=True)
    service = get_object_or_404(Service, pk=service_id, salon=salon, active=True)
    offers = (
        StylistService.objects.filter(service=service, stylist__active=True)
        .select_related("stylist")
        .order_by("stylist__sort_order", "stylist__name")
    )
    options = [{"offer": o, "first": first_available(o.stylist, o.effective_minutes)} for o in offers]
    if not options:
        raise Http404()
    return render(request, "booking/stylist.html", {
        "salon": salon,
        "service": service,
        "options": options,
        "step": 2,
        "steps": STEPS,
    })


def _parse_date(value, default):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return default


def _daypart(slot):
    hour = timezone.localtime(slot).hour
    if hour < 12:
        return "Formiddag"
    if hour < 17:
        return "Ettermiddag"
    return "Kveld"


def choose_time(request, slug, service_id, stylist_id):
    salon = get_object_or_404(Salon, slug=slug, active=True)
    service = get_object_or_404(Service, pk=service_id, salon=salon, active=True)
    stylist = get_object_or_404(Stylist, pk=stylist_id, salon=salon, active=True)
    offer = get_object_or_404(StylistService, stylist=stylist, service=service)

    today = timezone.localdate()
    last_day = today + timedelta(days=salon.booking_window_days)
    here = request.path

    if request.method == "POST":
        try:
            start = timezone.make_aware(datetime.strptime(request.POST.get("slot", ""), "%Y-%m-%dT%H:%M"))
        except ValueError:
            return redirect(here)
        try:
            booking = reserve_slot(service, stylist, start)
        except SlotUnavailable:
            messages.error(request, "Beklager, den tiden ble nettopp tatt. Velg en annen.")
            return redirect(f"{here}?dato={start.date():%Y-%m-%d}")
        return redirect("booking:details", ref=booking.reference)

    first_day = min(max(_parse_date(request.GET.get("fra"), today), today), last_day)
    span_end = min(first_day + timedelta(days=6), last_day)
    slots = slots_for_range(stylist, offer.effective_minutes, first_day, span_end)

    chosen = _parse_date(request.GET.get("dato"), None)
    if chosen not in slots:
        chosen = next((d for d in sorted(slots) if slots[d]), first_day)

    days = []
    for day in sorted(slots):
        days.append({
            "date": day,
            "count": len(slots[day]),
            "selected": day == chosen,
            "url": f"{here}?fra={first_day:%Y-%m-%d}&dato={day:%Y-%m-%d}",
        })

    groups = {}
    for slot in slots[chosen]:
        groups.setdefault(_daypart(slot), []).append(slot)

    previous_start = first_day - timedelta(days=7)
    next_start = first_day + timedelta(days=7)
    return render(request, "booking/time.html", {
        "salon": salon,
        "service": service,
        "stylist": stylist,
        "offer": offer,
        "days": days,
        "chosen": chosen,
        "groups": groups,
        "previous_url": f"{here}?fra={previous_start:%Y-%m-%d}" if first_day > today else None,
        "next_url": f"{here}?fra={next_start:%Y-%m-%d}" if next_start <= last_day else None,
        "step": 3,
        "steps": STEPS,
    })


def _get_booking(ref):
    return get_object_or_404(Booking.objects.select_related("salon", "stylist", "service"), reference=ref)


def _gate(booking):
    """Sender kunden videre hvis bestillingen ikke lenger kan fullføres. Gir None når alt er i orden."""
    if booking.status == Booking.CONFIRMED:
        return redirect("booking:confirmation", ref=booking.reference)
    if booking.status != Booking.RESERVED or booking.is_expired:
        return redirect("booking:expired", ref=booking.reference)
    return None


def details(request, ref):
    booking = _get_booking(ref)
    blocked = _gate(booking)
    if blocked:
        return blocked

    initial = {"name": booking.customer_name, "email": booking.customer_email, "phone": booking.customer_phone,
               "note": booking.note}
    form = CustomerForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        booking.customer_name = data["name"]
        booking.customer_email = data["email"]
        booking.customer_phone = data["phone"]
        booking.note = data["note"]
        booking.save(update_fields=["customer_name", "customer_email", "customer_phone", "note"])
        return redirect("booking:payment", ref=booking.reference)

    return render(request, "booking/details.html", {"booking": booking, "form": form, "step": 4, "steps": STEPS})


def payment(request, ref):
    booking = _get_booking(ref)
    blocked = _gate(booking)
    if blocked:
        return blocked
    if not booking.customer_email:
        return redirect("booking:details", ref=booking.reference)

    provider = get_provider()
    form = PaymentForm(request.POST or None, methods=provider.methods)
    if request.method == "POST" and form.is_valid():
        result = provider.charge(booking, form.cleaned_data["method"])
        if not result.success:
            messages.error(request, result.message or "Betalingen gikk ikke gjennom. Prøv igjen.")
        else:
            try:
                confirm_booking(booking, provider.name, result.reference)
            except HoldExpired:
                return redirect("booking:expired", ref=booking.reference)
            return redirect("booking:confirmation", ref=booking.reference)

    return render(request, "booking/payment.html", {
        "booking": booking,
        "form": form,
        "demo": provider.name == "mock",
        "step": 5,
        "steps": STEPS,
    })


def confirmation(request, ref):
    booking = _get_booking(ref)
    if booking.status != Booking.CONFIRMED:
        return redirect("booking:details", ref=booking.reference) if booking.status == Booking.RESERVED \
            else redirect("booking:expired", ref=booking.reference)
    return render(request, "booking/confirmation.html", {"booking": booking})


def expired(request, ref):
    booking = _get_booking(ref)
    retry = reverse("booking:time", args=[booking.salon.slug, booking.service_id, booking.stylist_id])
    return render(request, "booking/expired.html", {"booking": booking, "retry_url": retry})


def calendar_file(request, ref):
    booking = _get_booking(ref)
    if booking.status != Booking.CONFIRMED:
        raise Http404()

    def stamp(value):
        return value.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def esc(text):
        return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    salon = booking.salon
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Klippe//Bestilling//NO",
        "BEGIN:VEVENT",
        f"UID:{booking.reference}@klippe",
        f"DTSTAMP:{stamp(timezone.now())}",
        f"DTSTART:{stamp(booking.start)}",
        f"DTEND:{stamp(booking.end)}",
        f"SUMMARY:{esc(booking.service.name + ' hos ' + salon.name)}",
        f"LOCATION:{esc(f'{salon.address}, {salon.postal_code} {salon.city}')}",
        f"DESCRIPTION:{esc('Frisør: ' + booking.stylist.name + '. Referanse ' + booking.reference)}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    response = HttpResponse("\r\n".join(lines) + "\r\n", content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="time-{booking.reference}.ics"'
    return response
