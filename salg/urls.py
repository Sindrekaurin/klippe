from django.urls import path
from . import views

app_name = 'salg'

urlpatterns = [
    path('kontakt/', views.contact, name='contact'),
    path('checkout/', views.create_checkout_session, name='checkout'),
    path('webhook/stripe/', views.stripe_webhook, name='stripe_webhook'),
    path('suksess/', views.success, name='success'),
    path('generer-salong/', views.generate_salon_view, name='generate_salon'),
    
]