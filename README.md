# Klippe, bestillingssystem for frisører

Django-app der kunden velger behandling, frisør og tid på halvtimenivå, fyller inn opplysninger, betaler og får en bekreftelsesside. E-post og SMS legges i en utboks og sendes av en egen kommando.

## Kom i gang lokalt

Krever Python 3.10 eller nyere.

```
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py createsuperuser
python manage.py runserver
```

Åpne http://localhost:8000 for kundesiden og http://localhost:8000/admin/ for administrasjon.

## Slik er det bygget

Salong, frisør, behandling og tilbud ligger i modellene. Et tilbud kobler frisør til behandling og kan ha egen pris og egen varighet. Arbeidstid legges inn per ukedag i halvtimer, flere rader samme dag gir pauser. Fravær legges inn som datoperiode. Alle behandlinger har varighet i hele halvtimer, og en tid vises bare når alle halvtimene den trenger er ledige.

Når kunden velger en tid, holdes den av i 15 minutter (kan endres per salong). Utløper reservasjonen frigjøres tiden. Betalingen bekrefter bestillingen og legger varsler i utboksen.

## Betaling

Demoen bruker `MockProvider` i `booking/payments.py`. Den godkjenner alt og tar ikke imot kortdata. For ekte betaling lager du en klasse med `charge(booking, method)` for Vipps eller Stripe og peker `PAYMENT_PROVIDER` mot den.

## E-post og SMS

Ved bekreftet bestilling opprettes tre varsler: e-post til kunden, SMS til kunden og e-post til salongen. Tekstene ligger i `booking/templates/booking/notifications/`.

```
python manage.py send_notifications    # kjør hvert minutt
python manage.py queue_reminders       # kjør en gang om dagen, lager påminnelser for neste dag
```

Lokalt skrives alt til terminalen. I drift setter du SMTP-variablene i `.env.example`. For SMS lager du en klasse med `send(to, body)` i `booking/sms.py` og setter `SMS_BACKEND`.

## Legge ut på Railway

Koden pushes til GitHub, og Railway bygger den derfra. Oppsettet ligger i `railway.json`, `start.sh` og `requirements.txt`. Railway leser ikke `release:`-linjer i Procfile, så migreringer og statiske filer håndteres av `start.sh`.

1. Opprett et nytt prosjekt på Railway og velg «Deploy from GitHub repo».
2. Legg til en Postgres-database i prosjektet (New, Database, PostgreSQL). SQLite-filen forsvinner ved hver ny utrulling, så Postgres er nødvendig i drift.
3. Under Variables på web-tjenesten setter du `DATABASE_URL` til `${{Postgres.DATABASE_URL}}`, `DJANGO_SECRET_KEY` til en lang tilfeldig streng, og `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL` og `DJANGO_SUPERUSER_PASSWORD` for administratoren. Sett `SEED_DEMO=1` første gang for å legge inn demosalongen, og fjern den etterpå.
4. Under Settings, Networking, trykker du Generate Domain. Domenet leses fra `RAILWAY_PUBLIC_DOMAIN`, så `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` og `SITE_URL` trenger du ikke sette før du kobler på eget domene.

Helsesjekken ligger på `/healthz`.

### Varsler og påminnelser

E-post og SMS sendes av en egen tjeneste. Railways cron-jobber kan ikke kjøre oftere enn hvert femte minutt, så bruk en vanlig tjeneste som kjører hele tiden. Legg til en ny tjeneste fra samme GitHub-repo, gi den de samme variablene (spesielt `DATABASE_URL` og `DJANGO_SECRET_KEY`) og sett Custom Start Command til:

```
python manage.py run_worker
```

Den sender varsler hvert minutt og legger påminnelser for neste dag i køen klokken 17 norsk tid. Worker-tjenesten trenger ikke domene.

### E-post i drift

Railway sperrer utgående SMTP på Free, Trial og Hobby, og tillater det fra Pro. På lavere planer må du bruke en e-postleverandør som sender over HTTPS, og koble den på som Django-backend. Se `EMAIL_BACKEND` i `config/settings.py`.

## Neste steg

Avbestilling fra kundens side, ekte betaling, SMS-leverandør, eget innloggingsområde for frisørene og flere salonger med egne domener.
