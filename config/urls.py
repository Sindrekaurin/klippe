from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path

admin.site.site_header = "Klippe administrasjon"
admin.site.site_title = "Klippe"
admin.site.index_title = "Salonger, frisører og bestillinger"

urlpatterns = [
    path("healthz", lambda request: HttpResponse("ok", content_type="text/plain")),
    path("admin/", admin.site.urls),
    path("", include("booking.urls")),
]
