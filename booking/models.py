import secrets

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

SLOT_MINUTES = 30
WEEKDAYS = [
    (0, "Mandag"),
    (1, "Tirsdag"),
    (2, "Onsdag"),
    (3, "Torsdag"),
    (4, "Fredag"),
    (5, "Lørdag"),
    (6, "Søndag"),
]


def validate_half_hours(value):
    if value % SLOT_MINUTES:
        raise ValidationError("Varighet må være i hele halvtimer: 30, 60, 90 og så videre.")


def validate_half_hour_time(value):
    if value.minute % SLOT_MINUTES or value.second:
        raise ValidationError("Klokkeslett må ligge på hel eller halv time.")


def make_reference():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(8))


class Salon(models.Model):
    owner = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="salon",
        verbose_name="Eier",
    )
    name = models.CharField("Navn", max_length=120)
    slug = models.SlugField("Nettadresse", unique=True)
    tagline = models.CharField("Slagord", max_length=160, blank=True)
    description = models.TextField("Om salongen", blank=True)
    address = models.CharField("Adresse", max_length=160)
    postal_code = models.CharField("Postnummer", max_length=10)
    city = models.CharField("Sted", max_length=80)
    phone = models.CharField("Telefon", max_length=30, blank=True)
    email = models.EmailField("E-post for nye bestillinger")
    opening_note = models.CharField("Åpningstider (tekst på siden)", max_length=200, blank=True)
    hold_minutes = models.PositiveSmallIntegerField("Minutter en tid holdes under bestilling", default=15)
    min_notice_hours = models.PositiveSmallIntegerField("Minste varsel i timer", default=2)
    booking_window_days = models.PositiveSmallIntegerField("Hvor mange dager frem kan kunden bestille", default=60)
    active = models.BooleanField("Aktiv", default=True)

    class Meta:
        verbose_name = "salong"
        verbose_name_plural = "salonger"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Service(models.Model):
    salon = models.ForeignKey(Salon, on_delete=models.CASCADE, related_name="services")
    category = models.CharField("Kategori", max_length=60, help_text="For eksempel Klipp, Farge, Styling")
    category_order = models.PositiveSmallIntegerField("Rekkefølge på kategori", default=0)
    name = models.CharField("Behandling", max_length=120)
    description = models.CharField("Kort beskrivelse", max_length=240, blank=True)
    duration_minutes = models.PositiveSmallIntegerField("Varighet i minutter", validators=[validate_half_hours])
    price_nok = models.PositiveIntegerField("Pris i kroner")
    sort_order = models.PositiveSmallIntegerField("Rekkefølge", default=0)
    active = models.BooleanField("Aktiv", default=True)

    class Meta:
        verbose_name = "behandling"
        verbose_name_plural = "behandlinger"
        ordering = ["category_order", "category", "sort_order", "name"]

    def __str__(self):
        return f"{self.name} ({self.salon})"


class Stylist(models.Model):
    salon = models.ForeignKey(Salon, on_delete=models.CASCADE, related_name="stylists")
    name = models.CharField("Navn", max_length=120)
    title = models.CharField("Tittel", max_length=80, blank=True)
    bio = models.TextField("Kort presentasjon", blank=True)
    services = models.ManyToManyField(Service, through="StylistService", related_name="stylists")
    sort_order = models.PositiveSmallIntegerField("Rekkefølge", default=0)
    active = models.BooleanField("Aktiv", default=True)

    class Meta:
        verbose_name = "frisør"
        verbose_name_plural = "frisører"
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name

    @property
    def first_name(self):
        return self.name.split(" ")[0]

    @property
    def initials(self):
        parts = [p for p in self.name.split(" ") if p]
        return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


class StylistService(models.Model):
    """Hva en frisør tilbyr, med mulighet for egen pris og egen varighet."""

    stylist = models.ForeignKey(Stylist, on_delete=models.CASCADE, related_name="offers")
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="offers")
    price_nok = models.PositiveIntegerField("Egen pris", null=True, blank=True, help_text="Tomt gir behandlingens pris")
    duration_minutes = models.PositiveSmallIntegerField(
        "Egen varighet", null=True, blank=True, validators=[validate_half_hours], help_text="Tomt gir behandlingens varighet"
    )

    class Meta:
        verbose_name = "tilbud"
        verbose_name_plural = "tilbud"
        constraints = [models.UniqueConstraint(fields=["stylist", "service"], name="unique_stylist_service")]

    def __str__(self):
        return f"{self.stylist} tilbyr {self.service.name}"

    @property
    def effective_price(self):
        return self.price_nok if self.price_nok is not None else self.service.price_nok

    @property
    def effective_minutes(self):
        return self.duration_minutes or self.service.duration_minutes


class WorkingHours(models.Model):
    """Arbeidstid per ukedag. Flere rader samme dag gir pauser, for eksempel lunsj."""

    stylist = models.ForeignKey(Stylist, on_delete=models.CASCADE, related_name="working_hours")
    weekday = models.PositiveSmallIntegerField("Ukedag", choices=WEEKDAYS)
    start = models.TimeField("Fra", validators=[validate_half_hour_time])
    end = models.TimeField("Til", validators=[validate_half_hour_time])

    class Meta:
        verbose_name = "arbeidstid"
        verbose_name_plural = "arbeidstider"
        ordering = ["weekday", "start"]

    def __str__(self):
        return f"{self.get_weekday_display()} {self.start:%H:%M} til {self.end:%H:%M}"

    def clean(self):
        if self.start and self.end and self.end <= self.start:
            raise ValidationError("Sluttid må være etter starttid.")


class TimeOff(models.Model):
    stylist = models.ForeignKey(Stylist, on_delete=models.CASCADE, related_name="time_off")
    start_date = models.DateField("Fra dato")
    end_date = models.DateField("Til dato")
    reason = models.CharField("Årsak", max_length=120, blank=True)

    class Meta:
        verbose_name = "fravær"
        verbose_name_plural = "fravær"
        ordering = ["start_date"]

    def __str__(self):
        return f"{self.stylist} borte {self.start_date} til {self.end_date}"

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError("Sluttdato kan ikke være før startdato.")


class BookingQuerySet(models.QuerySet):
    def blocking(self, now=None):
        """Bestillinger som opptar tid: bekreftede og reserverte som ikke har gått ut."""
        now = now or timezone.now()
        return self.filter(
            Q(status=Booking.CONFIRMED) | Q(status=Booking.RESERVED, expires_at__gt=now)
        )


class Booking(models.Model):
    RESERVED, CONFIRMED, CANCELLED, EXPIRED = "reserved", "confirmed", "cancelled", "expired"
    STATUS = [
        (RESERVED, "Reservert"),
        (CONFIRMED, "Bekreftet"),
        (CANCELLED, "Avbestilt"),
        (EXPIRED, "Utløpt"),
    ]
    UNPAID, PAID, REFUND_DUE, REFUNDED = "unpaid", "paid", "refund_due", "refunded"
    PAYMENT_STATUS = [
        (UNPAID, "Ikke betalt"),
        (PAID, "Betalt"),
        (REFUND_DUE, "Skal refunderes"),
        (REFUNDED, "Refundert"),
    ]

    reference = models.CharField("Referanse", max_length=8, unique=True, default=make_reference, editable=False)
    salon = models.ForeignKey(Salon, on_delete=models.PROTECT, related_name="bookings")
    stylist = models.ForeignKey(Stylist, on_delete=models.PROTECT, related_name="bookings")
    service = models.ForeignKey(Service, on_delete=models.PROTECT, related_name="bookings")
    start = models.DateTimeField("Starter")
    end = models.DateTimeField("Slutter")
    duration_minutes = models.PositiveSmallIntegerField("Varighet")
    price_nok = models.PositiveIntegerField("Pris")

    status = models.CharField("Status", max_length=12, choices=STATUS, default=RESERVED)
    payment_status = models.CharField("Betaling", max_length=12, choices=PAYMENT_STATUS, default=UNPAID)
    payment_provider = models.CharField(max_length=30, blank=True)
    payment_reference = models.CharField(max_length=80, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    customer_name = models.CharField("Navn", max_length=120, blank=True)
    customer_email = models.EmailField("E-post", blank=True)
    customer_phone = models.CharField("Mobil", max_length=20, blank=True)
    note = models.TextField("Melding", blank=True)

    expires_at = models.DateTimeField("Reservasjonen utløper")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = BookingQuerySet.as_manager()

    class Meta:
        verbose_name = "bestilling"
        verbose_name_plural = "bestillinger"
        ordering = ["-start"]
        indexes = [models.Index(fields=["stylist", "start"])]

    def __str__(self):
        return f"{self.reference} {self.start:%d.%m.%Y %H:%M} {self.customer_name or 'uten navn'}"

    @property
    def is_expired(self):
        return self.status == self.RESERVED and self.expires_at <= timezone.now()


class Notification(models.Model):
    """Utboks for e-post og SMS. Rader opprettes ved hendelser og sendes av kommandoen send_notifications."""

    EMAIL, SMS = "email", "sms"
    CHANNELS = [(EMAIL, "E-post"), (SMS, "SMS")]
    QUEUED, SENT, FAILED = "queued", "sent", "failed"
    STATUS = [(QUEUED, "I kø"), (SENT, "Sendt"), (FAILED, "Feilet")]

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField("Type", max_length=30)
    channel = models.CharField("Kanal", max_length=5, choices=CHANNELS)
    recipient = models.CharField("Mottaker", max_length=160)
    subject = models.CharField("Emne", max_length=200, blank=True)
    body = models.TextField("Tekst")
    html_body = models.TextField("HTML", blank=True)
    send_after = models.DateTimeField("Send etter", default=timezone.now)
    status = models.CharField("Status", max_length=8, choices=STATUS, default=QUEUED)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "varsel"
        verbose_name_plural = "varsler"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_channel_display()} {self.kind} til {self.recipient}"