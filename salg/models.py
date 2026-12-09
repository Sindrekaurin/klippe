from django.db import models
from django.utils import timezone


class Lead(models.Model):
    """Kontaktskjema fra landingssiden."""
    SALON_SIZE_CHOICES = [
        ('1-2', '1–2 ansatte'),
        ('3-5', '3–5 ansatte'),
        ('6-10', '6–10 ansatte'),
        ('10+', 'Over 10 ansatte'),
    ]

    name = models.CharField("Navn", max_length=100)
    salon_name = models.CharField("Salongnavn", max_length=150)
    email = models.EmailField("E-post")
    phone = models.CharField("Telefon", max_length=20, blank=True)
    size = models.CharField("Størrelse", max_length=10, choices=SALON_SIZE_CHOICES, blank=True)
    message = models.TextField("Melding", blank=True)
    created_at = models.DateTimeField("Opprettet", auto_now_add=True)
    is_contacted = models.BooleanField("Kontaktet", default=False)

    class Meta:
        verbose_name = "Lead"
        verbose_name_plural = "Leads"
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.salon_name} ({self.name})"


class StripeEvent(models.Model):
    """Lagrer Stripe-hendelser for å unngå dobbelbehandling (idempotens)."""
    event_id = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Stripe-hendelse"
        verbose_name_plural = "Stripe-hendelser"
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.event_type} ({self.event_id})"


class Subscription(models.Model):
    """Abonnement koblet mot Stripe og isolert Railway-miljø."""
    STATUS_CHOICES = [
        ('trial', 'Prøveperiode'),
        ('active', 'Aktiv'),
        ('past_due', 'Forfalt'),
        ('canceled', 'Kansellert'),
    ]
    PLAN_CHOICES = [
        ('starter', 'Starter'),
        ('pro', 'Pro'),
        ('enterprise', 'Enterprise'),
    ]

    salon_name = models.CharField("Salongnavn", max_length=150)
    contact_email = models.EmailField("Kontakt-e-post")
    plan = models.CharField("Plan", max_length=20, choices=PLAN_CHOICES, default='starter')
    status = models.CharField("Status", max_length=20, choices=STATUS_CHOICES, default='trial')
    
    # Felt for Stripe-integrasjon
    external_customer_id = models.CharField("Kunde-ID (Stripe)", max_length=100, blank=True)
    external_subscription_id = models.CharField("Abonnements-ID (Stripe)", max_length=100, blank=True)
    
    # Felt for Railway-infrastruktur
    environment_url = models.URLField("Miljø-URL (Railway)", blank=True)
    railway_app_id = models.CharField("Railway App ID", max_length=100, blank=True)
    railway_db_id = models.CharField("Railway DB ID", max_length=100, blank=True)
    
    trial_ends_at = models.DateTimeField("Prøveperiode slutter", null=True, blank=True)
    created_at = models.DateTimeField("Opprettet", auto_now_add=True)

    class Meta:
        verbose_name = "Abonnement"
        verbose_name_plural = "Abonnementer"
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.salon_name} – {self.get_plan_display()} ({self.get_status_display()})"

    def start_trial(self, days=14):
        """Starter en prøveperiode."""
        self.trial_ends_at = timezone.now() + timezone.timedelta(days=days)
        self.status = 'trial'
        self.save()

    def is_active(self):
        """Sjekker om abonnementet er aktivt brukt til tilgangskontroll."""
        if self.status == 'active':
            return True
        if self.status == 'trial' and self.trial_ends_at:
            return timezone.now() < self.trial_ends_at
        return False