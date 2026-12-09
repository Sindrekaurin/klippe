from django.urls import path

from . import views

app_name = "booking"

urlpatterns = [
    path("", views.home, name="home"),
    path("s/<slug:slug>/", views.salon_detail, name="salon"),
    path("s/<slug:slug>/bestill/<int:service_id>/", views.choose_stylist, name="stylist"),
    path("s/<slug:slug>/bestill/<int:service_id>/<int:stylist_id>/", views.choose_time, name="time"),
    path("bestilling/<str:ref>/", views.details, name="details"),
    path("bestilling/<str:ref>/betaling/", views.payment, name="payment"),
    path("bestilling/<str:ref>/bekreftelse/", views.confirmation, name="confirmation"),
    path("bestilling/<str:ref>/kalender.ics", views.calendar_file, name="ics"),
    path("bestilling/<str:ref>/utlopt/", views.expired, name="expired"),
]
