from datetime import time

from django.core.management.base import BaseCommand
from django.db import transaction

from booking.models import Salon, Service, Stylist, StylistService, WorkingHours

SERVICES = [
    ("Klipp", 1, "Dameklipp", "Konsultasjon, vask, klipp og føn.", 60, 890),
    ("Klipp", 2, "Herreklipp", "Klipp og stylet finish.", 30, 590),
    ("Klipp", 3, "Barneklipp", "For barn under 12 år.", 30, 390),
    ("Klipp", 4, "Skjegg og kantklipp", "Trimming og forming av skjegg.", 30, 350),
    ("Farge", 1, "Rotfarge", "Dekker nye rothår med samme farge.", 90, 1190),
    ("Farge", 2, "Helfarge", "Ny farge fra rot til tupp, inkludert føn.", 120, 1490),
    ("Farge", 3, "Striper og lysning", "Folie eller frihåndsteknikk.", 150, 1990),
    ("Farge", 4, "Toning", "Gir farge glans og fjerner uønskede toner.", 60, 790),
    ("Styling", 1, "Føn og styling", "Vask, føn og styling.", 60, 690),
    ("Styling", 2, "Oppsett til fest", "Prøveoppsett kan bestilles separat.", 90, 1290),
    ("Behandling", 1, "Dyprens og hårkur", "Intensiv pleie for tørt og skadet hår.", 60, 790),
    ("Behandling", 2, "Keratinbehandling", "Glatter og gir langvarig glans.", 180, 2990),
]

STYLISTS = [
    {
        "name": "Ingrid Solheim", "title": "Frisørmester",
        "bio": "Over femten års erfaring med klipp og styling. Elsker rene linjer og hår som er enkelt å leve med.",
        "offers": {"Dameklipp": (990, None), "Barneklipp": (None, None), "Føn og styling": (None, None),
                   "Oppsett til fest": (None, None), "Dyprens og hårkur": (None, None)},
        "hours": {0: [("09:00", "16:00")], 1: [("09:00", "12:00"), ("12:30", "17:00")], 2: [("09:00", "16:00")],
                  3: [("11:00", "20:00")], 4: [("09:00", "15:00")]},
    },
    {
        "name": "Marius Aas", "title": "Herrefrisør",
        "bio": "Spesialist på herreklipp, fade og skjeggpleie. Kommer gjerne med råd om produkter.",
        "offers": {"Herreklipp": (None, None), "Barneklipp": (None, None), "Skjegg og kantklipp": (None, None),
                   "Føn og styling": (None, 30)},
        "hours": {1: [("10:00", "18:00")], 2: [("10:00", "18:00")], 3: [("10:00", "19:00")],
                  4: [("09:00", "17:00")], 5: [("10:00", "15:00")]},
    },
    {
        "name": "Camilla Berg", "title": "Fargespesialist",
        "bio": "Jobber med alt fra naturlige nyanser til kraftige fargeskift. Alltid grundig konsultasjon først.",
        "offers": {"Rotfarge": (None, None), "Helfarge": (None, None), "Striper og lysning": (None, None),
                   "Toning": (None, None), "Keratinbehandling": (None, None), "Dameklipp": (None, None)},
        "hours": {0: [("09:00", "17:00")], 2: [("09:00", "12:00"), ("12:30", "17:00")], 3: [("09:00", "17:00")],
                  4: [("09:00", "16:00")], 5: [("09:00", "14:00")]},
    },
]


def parse(value):
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


class Command(BaseCommand):
    help = "Oppretter en demosalong med frisører, behandlinger og arbeidstider."

    @transaction.atomic
    def handle(self, *args, **options):
        salon, _ = Salon.objects.update_or_create(
            slug="nordlys",
            defaults=dict(
                name="Salong Nordlys",
                tagline="Hår som passer deg og hverdagen din",
                description=(
                    "Vi er en liten salong med tre frisører og god tid til hver kunde. Du får alltid en samtale "
                    "om hva du ønsker før vi starter, og vi forklarer hva som er realistisk."
                ),
                address="Kirkegata 14", postal_code="0153", city="Oslo",
                phone="22 00 00 00", email="post@example.com",
                opening_note="Tirsdag til fredag 09 til 19, lørdag 10 til 15",
            ),
        )
        services = {}
        category_order = {"Klipp": 1, "Farge": 2, "Styling": 3, "Behandling": 4}
        for category, order, name, description, minutes, price in SERVICES:
            services[name], _ = Service.objects.update_or_create(
                salon=salon, name=name,
                defaults=dict(category=category, category_order=category_order[category], sort_order=order, description=description,
                              duration_minutes=minutes, price_nok=price),
            )
        for position, data in enumerate(STYLISTS):
            stylist, _ = Stylist.objects.update_or_create(
                salon=salon, name=data["name"],
                defaults=dict(title=data["title"], bio=data["bio"], sort_order=position),
            )
            stylist.offers.all().delete()
            for service_name, (price, minutes) in data["offers"].items():
                StylistService.objects.create(stylist=stylist, service=services[service_name],
                                              price_nok=price, duration_minutes=minutes)
            stylist.working_hours.all().delete()
            for weekday, windows in data["hours"].items():
                for start, end in windows:
                    WorkingHours.objects.create(stylist=stylist, weekday=weekday, start=parse(start), end=parse(end))
        self.stdout.write(self.style.SUCCESS("Demosalongen Nordlys er opprettet. Åpne / i nettleseren."))
