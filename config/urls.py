from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse
from django.urls import URLPattern, include, path
from pathlib import Path
from django.http import FileResponse
from django.urls import path
from salg import urls as salg_urls
SITEMAP = Path(__file__).parent / "sitemap.xml"

admin.site.site_header = "Klippe administrasjon"
admin.site.site_title = "Klippe"
admin.site.index_title = "Salonger, frisører og bestillinger"

# Navn på salgs-URL-er som skal være åpne uten innlogging, for eksempel Stripe sin webhook.
APNE_SALGS_URLER = {"stripe_webhook"}


def krev_admin(patterns):
    """Krever innlogget administrator (is_staff) på alle URL-er som ikke er unntatt."""
    return [
        p if p.name in APNE_SALGS_URLER
        else URLPattern(p.pattern, staff_member_required(p.callback), p.default_args, p.name)
        for p in patterns
    ]

def sitemap(request):
    return FileResponse(SITEMAP.open("rb"), content_type="application/xml")


urlpatterns = [
    path("healthz", lambda request: HttpResponse("ok", content_type="text/plain")),
    path("admin/", admin.site.urls),
    path("sitemap.xml", sitemap),
    path("", include("booking.urls")),
    path("", include((krev_admin(salg_urls.urlpatterns), getattr(salg_urls, "app_name", None)))),
]