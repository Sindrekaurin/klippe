import stripe
import logging
import threading
from django.conf import settings
from django.shortcuts import render, redirect
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib import messages
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.contrib.admin.views.decorators import staff_member_required
from django.core.cache import cache
from .models import Subscription, StripeEvent
from .forms import ContactForm
from .generate_customer_environment import generate_customer_environment
from config.notifications import notification_service

logger = logging.getLogger(__name__)

stripe.api_key = settings.STRIPE_SECRET_KEY


# ---------------------------------------------------------
# Hjelpefunksjon: Kjør miljøopprettelse i bakgrunnen
# ---------------------------------------------------------
def _setup_environment_in_background(salon_name, customer_email):
    """
    Kjører generate_customer_environment i en egen tråd, slik at webhooken
    kan svare Stripe umiddelbart.
    """
    try:
        logger.info(f"Starter miljøopprettelse for {salon_name} i bakgrunnen...")
        result = generate_customer_environment(salon_name, customer_email)

        if result.get('success'):
            # Oppdater abonnementet med den nye URL-en
            try:
                sub = Subscription.objects.get(contact_email=customer_email)
                sub.environment_url = result['url']
                sub.railway_app_id = result['app_service_id']
                sub.railway_db_id = result['db_service_id']
                sub.save()
                logger.info(f"Miljø klart for {salon_name}: {result['url']}")
            except Subscription.DoesNotExist:
                logger.error(f"Fant ikke abonnement for {customer_email} under oppdatering.")

            # Send e-post med den nye URL-en via notifications-tjenesten
            notification_service.send(
                channel='email',
                recipient=customer_email,
                subject='Klippe er klart! Her er din innlogging',
                message=(
                    f'Hei,\n\n'
                    f'Miljøet for {salon_name} er nå klart.\n\n'
                    f'Du kan logge inn her: {result["url"]}\n\n'
                    f'Vennlig hilsen\nKlippe'
                ),
            )
        else:
            logger.error(f"Klarte ikke å opprette miljø for {salon_name}: {result.get('error')}")
            # Varsle admin om at noe gikk galt
            notification_service.send(
                channel='email',
                recipient=settings.CONTACT_EMAIL,
                subject=f"Feil under opprettelse av miljø for {salon_name}",
                message=f"Klarte ikke å opprette miljø.\n\nFeil: {result.get('error')}",
            )
    except Exception as e:
        logger.exception(f"Uventet feil under miljøopprettelse for {salon_name}: {e}")


# ---------------------------------------------------------
# 1. Kontaktskjema (leads)
# ---------------------------------------------------------
def _over_grensen(nokkel, maks, sekunder=3600):
    cache.add(nokkel, 0, sekunder)
    return cache.incr(nokkel) > maks


def contact(request):
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            takk = "Takk! Vi har mottatt henvendelsen din."

            if form.er_bot():
                logger.info("Kontaktskjema: stoppet antatt bot")
                messages.success(request, takk)  # samme svar som til mennesker
                return redirect('salg:contact')

            ip = request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR')
            if _over_grensen(f"kontakt:ip:{ip}", maks=5):
                messages.error(request, "For mange henvendelser. Prøv igjen om en time.")
                return redirect('salg:contact')

            lead = form.save()

            notification_service.send(
                channel='email',
                recipient=settings.CONTACT_EMAIL,
                subject=f"Ny henvendelse fra {lead.salon_name}",
                message=(
                    f"Navn: {lead.name}\n"
                    f"Salong: {lead.salon_name}\n"
                    f"E-post: {lead.email}\n"
                    f"Telefon: {lead.phone or '-'}\n"
                    f"Størrelse: {lead.get_size_display() or '-'}\n\n"
                    f"Melding:\n{lead.message}"
                ),
            )

            # Maks 2 kvitteringer i døgnet til samme adresse
            if not _over_grensen(f"kontakt:mail:{lead.email.lower()}", maks=2, sekunder=86400):
                notification_service.send(
                    channel='email',
                    recipient=lead.email,
                    subject="Takk for din henvendelse – Klippe",
                    message=(
                        f"Hei {lead.name},\n\n"
                        f"Takk for at du tok kontakt! Vi har mottatt henvendelsen din "
                        f"og kommer tilbake til deg innen 1–2 virkedager.\n\n"
                        f"Vennlig hilsen\nKlippe"
                    ),
                )

            messages.success(request, takk)
            return redirect('salg:contact')
    else:
        form = ContactForm()

    return render(request, 'salg/contact.html', {'form': form})


# ---------------------------------------------------------
# 2. Stripe Checkout
# ---------------------------------------------------------
def create_checkout_session(request):
    if request.method == 'POST':
        email = request.POST.get('email')
        salon_name = request.POST.get('salon_name', 'Ny salong')

        # Fast månedspris – du bestemmer beløpet her, ikke i Stripe Dashboard
        MANEDSPRIS = 29900  # 299 kr i øre

        try:
            checkout_session = stripe.checkout.Session.create(
                mode='subscription',
                allowed_payment_method_types=['card'],
                line_items=[{
                    'price_data': {
                        'currency': 'nok',
                        'product_data': {
                            'name': 'Klippe Abonnement',
                            'description': 'En tjeneste levert av Grefur AS for frisørsalonger.',
                            'images': ['https://pixabay.com/images/download/engin_akyurt-hairdresser-4682912_1920.jpg'],
                        },
                        'unit_amount': MANEDSPRIS,
                        'recurring': {
                            'interval': 'month',
                        },
                    },
                    'quantity': 1,
                }],
                customer_email=email,
                subscription_data={
                    'trial_period_days': 30,
                    'metadata': {
                        'salon_name': salon_name,
                    },
                },
                custom_text={
                    'submit': {
                        'message': 'Du blir ikke trukket før etter prøveperioden. Du kan avbryte når som helst.'
                    }
                },
                metadata={
                    'salon_name': salon_name,
                },
                success_url=request.build_absolute_uri(reverse('salg:success')),
                cancel_url=request.build_absolute_uri(reverse('salg:contact')),
            )
            return redirect(checkout_session.url)
        except Exception as e:
            messages.error(request, f"Kunne ikke starte betaling: {e}")
            return redirect('salg:contact')

    return render(request, 'salg/checkout.html')


# ---------------------------------------------------------
# 3. Stripe Webhook (kjerne-automatiseringen)
# ---------------------------------------------------------
@csrf_exempt
def stripe_webhook(request):
    """Mottar hendelser fra Stripe."""
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except ValueError:
        return HttpResponse(status=400)
    except stripe.error.SignatureVerificationError:
        return HttpResponse(status=400)

    # Idempotens: har vi allerede behandlet denne hendelsen?
    if StripeEvent.objects.filter(event_id=event['id']).exists():
        return HttpResponse(status=200)

    # Håndter hendelsen
    if event['type'] == 'checkout.session.completed':
        session = event['data']['object']
        customer_email = session.get('customer_details', {}).get('email')
        subscription_id = session.get('subscription')
        customer_id = session.get('customer')
        salon_name = session.get('metadata', {}).get('salon_name', 'Ny salong')

        if customer_email and subscription_id:
            # 1. Opprett/oppdater abonnementet (rask databaseoperasjon)
            sub, created = Subscription.objects.get_or_create(
                contact_email=customer_email,
                defaults={'salon_name': salon_name}
            )
            sub.external_subscription_id = subscription_id
            sub.external_customer_id = customer_id
            sub.status = 'trial'
            sub.start_trial(days=30) # Matcher Stripe sin 30 dagers prøveperiode
            sub.save()

            # 2. Opprett salongen (aktiver når du har en Salon-modell)
            # from booking.models import Salon
            # Salon.objects.get_or_create(
            #     name=salon_name,
            #     defaults={'owner_email': customer_email}
            # )

            # 3. Send umiddelbar e-post om at vi har mottatt bestillingen via notifications-tjenesten
            notification_service.send(
                channel='email',
                recipient=customer_email,
                subject='Velkommen til Klippe!',
                message=(
                    f'Hei,\n\n'
                    f'Takk for at du valgte Klippe for {salon_name}.\n\n'
                    f'Du er nå i en prøveperiode på 30 dager. Vi setter nå opp ditt eget, isolerte system. '
                    f'Du vil motta en ny e-post med din personlige innloggingslenke om få minutter.\n\n'
                    f'Vennlig hilsen\nKlippe'
                ),
            )

            # 4. Start opprettelsen av det isolerte miljøet i bakgrunnen
            # Dette gjør at Stripe får svar med en gang, mens serveren bygges i bakgrunnen.
            threading.Thread(
                target=_setup_environment_in_background,
                args=(salon_name, customer_email),
                daemon=True
            ).start()

    # Lagre hendelsen slik at vi ikke behandler den igjen
    StripeEvent.objects.create(event_id=event['id'], event_type=event['type'])

    return HttpResponse(status=200)


# ---------------------------------------------------------
# 4. Suksess-side
# ---------------------------------------------------------
def success(request):
    """Landingsside etter vellykket betaling."""
    return render(request, 'salg/success.html', {'debug': settings.DEBUG})


@require_POST
@staff_member_required  # Kun innloggede admins kan bruke den
def generate_salon_view(request):
    """Utviklerknapp: Generer et testmiljø for en salong."""
    # Henter data fra det siste abonnementet (eller du kan sende inn via skjema)
    last_sub = Subscription.objects.order_by('-created_at').first()
    
    if not last_sub:
        messages.error(request, "Ingen abonnementer funnet å generere for.")
        return redirect('salg:success')

    try:
        result = generate_customer_environment(last_sub.salon_name, last_sub.contact_email)
        
        if result['success']:
            last_sub.environment_url = result['url']
            last_sub.railway_app_id = result['app_service_id']
            last_sub.railway_db_id = result['db_service_id']
            last_sub.save()
            messages.success(request, f"Salongsystem generert! URL: {result['url']}")
        else:
            messages.error(request, f"Generering feilet: {result['error']}")
            
    except Exception as e:
        messages.error(request, f"Uventet feil: {e}")

    return redirect('salg:success')