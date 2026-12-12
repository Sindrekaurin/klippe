"""Innstillinger for Klippe.

Alt som varierer mellom lokal utvikling og drift styres av miljøvariabler.
"""
import os
import warnings
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent.parent

env = os.environ.get


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


def add_once(items, value):
    if value not in items:
        items.append(value)


# ---------------------------------------------------------
# Miljø og sikkerhet
# ---------------------------------------------------------
ON_RAILWAY = bool(env("RAILWAY_ENVIRONMENT_NAME") or env("RAILWAY_PROJECT_ID"))
RAILWAY_DOMAIN = env("RAILWAY_PUBLIC_DOMAIN", "").strip()

SECRET_KEY = env("DJANGO_SECRET_KEY", "")
DEBUG = env("DJANGO_DEBUG", "0" if SECRET_KEY else "1") == "1"

if not SECRET_KEY:
    if not DEBUG or ON_RAILWAY:
        raise ImproperlyConfigured("Sett DJANGO_SECRET_KEY i miljøvariablene.")
    SECRET_KEY = "kun-for-lokal-utvikling"

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# ---------------------------------------------------------
# Domener
# ---------------------------------------------------------
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

if RAILWAY_DOMAIN:
    add_once(ALLOWED_HOSTS, RAILWAY_DOMAIN)
    add_once(CSRF_TRUSTED_ORIGINS, f"https://{RAILWAY_DOMAIN}")

if ON_RAILWAY:
    add_once(ALLOWED_HOSTS, "healthcheck.railway.app")

SITE_URL = env(
    "SITE_URL",
    f"https://{RAILWAY_DOMAIN}" if RAILWAY_DOMAIN else "http://localhost:8000",
).rstrip("/")

# ---------------------------------------------------------
# Applikasjon
# ---------------------------------------------------------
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
    "config.middleware.FrameAncestorsMiddleware",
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

# ---------------------------------------------------------
# Database: MySQL, DATABASE_URL eller SQLite (i den rekkefølgen)
# ---------------------------------------------------------
if env("MYSQLHOST"):
    import pymysql

    # PyMySQL erstatter mysqlclient og må oppgi en versjon Django godtar.
    pymysql.version_info = (2, 2, 1, "final", 0)
    pymysql.install_as_MySQLdb()

    database = {
        "ENGINE": "django.db.backends.mysql",
        "HOST": env("MYSQLHOST"),
        "PORT": env("MYSQLPORT", "3306"),
        "USER": env("MYSQLUSER", "root"),
        "PASSWORD": env("MYSQLPASSWORD", ""),
        "NAME": env("MYSQLDATABASE", "railway"),
        "CONN_MAX_AGE": 600,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"charset": "utf8mb4"},
    }
elif env("DATABASE_URL"):
    import dj_database_url

    database = dj_database_url.parse(
        env("DATABASE_URL"), conn_max_age=600, conn_health_checks=True
    )
else:
    if ON_RAILWAY:
        warnings.warn("SQLite på Railway slettes ved utrulling uten et volum.")
    database = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": env("DATABASE_PATH", BASE_DIR / "db.sqlite3"),
    }

DATABASES = {"default": database}

# ---------------------------------------------------------
# Passord, språk og tid
# ---------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]

LANGUAGE_CODE = "nb"
TIME_ZONE = "Europe/Oslo"
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------
# Statiske filer
# ---------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# ---------------------------------------------------------
# Logging (til konsollen, så det vises på Railway)
# ---------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}

# ---------------------------------------------------------
# E-post (SparkPost) og SMS
# ---------------------------------------------------------
SPARKPOST_API_KEY = env("SPARKPOST_API_KEY", "")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "")
CONTACT_EMAIL = env("CONTACT_EMAIL", DEFAULT_FROM_EMAIL)  # mottaker av leads

if not DEFAULT_FROM_EMAIL:
    if not DEBUG:
        raise ImproperlyConfigured("Sett DEFAULT_FROM_EMAIL, ellers virker ikke e-post.")
    warnings.warn("DEFAULT_FROM_EMAIL er tom, så e-post virker ikke.")

SMS_BACKEND = env("SMS_BACKEND", "booking.sms.ConsoleSMSBackend")
SMS_SENDER = env("SMS_SENDER", "Klippe")

# ---------------------------------------------------------
# Betaling
# ---------------------------------------------------------
# "mock" godkjenner alt (demo). Se booking/payments.py for Vipps eller Stripe.
PAYMENT_PROVIDER = env("PAYMENT_PROVIDER", "mock")

STRIPE_PUBLIC_KEY = env("STRIPE_PUBLIC_KEY", "")
STRIPE_SECRET_KEY = env("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = env("STRIPE_WEBHOOK_SECRET", "")
STRIPE_PRICE_ID = env("STRIPE_PRICE_ID", "")

# ---------------------------------------------------------
# Railway API (oppretter kundemiljøer automatisk)
# ---------------------------------------------------------
RAILWAY_API_TOKEN = env("RAILWAY_API_TOKEN", "")
RAILWAY_PROJECT_ID = env("RAILWAY_PROJECT_ID", "")
RAILWAY_ENVIRONMENT_ID = env("RAILWAY_ENVIRONMENT_ID", "")
RAILWAY_GITHUB_REPO = env("RAILWAY_GITHUB_REPO", "")
RAILWAY_GITHUB_BRANCH = env("RAILWAY_GITHUB_BRANCH", "main")
