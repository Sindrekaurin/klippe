"""Innstillinger for Klippe. Alt som varierer mellom lokal utvikling og drift styres av miljøvariabler."""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

# --- START PÅKREVD FOR .env ---
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
# --- SLUTT PÅKREVD FOR .env ---

BASE_DIR = Path(__file__).resolve().parent.parent


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


ON_RAILWAY = bool(os.environ.get("RAILWAY_ENVIRONMENT_NAME") or os.environ.get("RAILWAY_PROJECT_ID"))
RAILWAY_DOMAIN = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
DEBUG = os.environ.get("DJANGO_DEBUG", "0" if SECRET_KEY else "1") == "1"
if not SECRET_KEY:
    if not DEBUG or ON_RAILWAY:
        raise ImproperlyConfigured("Sett DJANGO_SECRET_KEY i miljøvariablene.")
    SECRET_KEY = "kun-for-lokal-utvikling"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
if RAILWAY_DOMAIN:
    # Railway gir tjenesten et eget domene og setter det i RAILWAY_PUBLIC_DOMAIN.
    if RAILWAY_DOMAIN not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(RAILWAY_DOMAIN)
    if f"https://{RAILWAY_DOMAIN}" not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(f"https://{RAILWAY_DOMAIN}")
if ON_RAILWAY and "healthcheck.railway.app" not in ALLOWED_HOSTS:
    # Railways helsesjekk kommer fra dette vertsnavnet.
    ALLOWED_HOSTS.append("healthcheck.railway.app")
SITE_URL = os.environ.get("SITE_URL", f"https://{RAILWAY_DOMAIN}" if RAILWAY_DOMAIN else "http://localhost:8000").rstrip("/")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "booking",
    "salg",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# MySQL når MYSQLHOST er satt, Postgres (eller annen URL) når DATABASE_URL er satt, ellers SQLite lokalt.
if os.environ.get("MYSQLHOST"):
    import pymysql

    # Django krever mysqlclient 2.2.1 eller nyere. PyMySQL brukes som erstatning og må oppgi en slik versjon.
    pymysql.version_info = (2, 2, 1, "final", 0)
    pymysql.install_as_MySQLdb()
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "HOST": os.environ["MYSQLHOST"],
            "PORT": os.environ.get("MYSQLPORT", "3306"),
            "USER": os.environ.get("MYSQLUSER", "root"),
            "PASSWORD": os.environ.get("MYSQLPASSWORD", ""),
            "NAME": os.environ.get("MYSQLDATABASE", "railway"),
            "CONN_MAX_AGE": 600,
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {"charset": "utf8mb4"},
        }
    }
elif os.environ.get("DATABASE_URL"):
    import dj_database_url

    DATABASES = {
        "default": dj_database_url.parse(os.environ["DATABASE_URL"], conn_max_age=600, conn_health_checks=True),
    }
#elif ON_RAILWAY:
#    raise ImproperlyConfigured("Sett MYSQLHOST eller DATABASE_URL. SQLite slettes ved hver utrulling.")
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("DATABASE_PATH", BASE_DIR / "db.sqlite3"),
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "nb"
TIME_ZONE = "Europe/Oslo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# Feil og advarsler skrives til konsollen, så de vises i loggene på Railway.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {"django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False}},
}

# E-post. Konsollbackend lokalt, SMTP i drift (sett EMAIL_HOST med flere).
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "1") == "1"
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Klippe <bestilling@example.com>")

# SMS. Standard skriver til konsollen. Bytt til en egen backend når leverandør er valgt.
SMS_BACKEND = os.environ.get("SMS_BACKEND", "booking.sms.ConsoleSMSBackend")
SMS_SENDER = os.environ.get("SMS_SENDER", "Klippe")

# Betaling. "mock" godkjenner alt og brukes til demo. Se booking/payments.py for å koble på Vipps eller Stripe.
PAYMENT_PROVIDER = os.environ.get("PAYMENT_PROVIDER", "mock")

# Mottaker av kontaktskjema (leads)
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", DEFAULT_FROM_EMAIL)

# Stripe
STRIPE_PUBLIC_KEY = os.environ.get("STRIPE_PUBLIC_KEY", "")
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
STRIPE_PRICE_ID = os.environ.get("STRIPE_PRICE_ID", "")

# Railway API (for automatisk opprettelse av kundemiljøer)
RAILWAY_API_TOKEN = os.environ.get("RAILWAY_API_TOKEN", "")
RAILWAY_PROJECT_ID = os.environ.get("RAILWAY_PROJECT_ID", "")
RAILWAY_ENVIRONMENT_ID = os.environ.get("RAILWAY_ENVIRONMENT_ID", "")
RAILWAY_GITHUB_REPO = os.environ.get("RAILWAY_GITHUB_REPO", "")
RAILWAY_GITHUB_BRANCH = os.environ.get("RAILWAY_GITHUB_BRANCH", "main")