from django.contrib import admin
from django.utils.html import format_html
from .models import Lead, Subscription, StripeEvent


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ('salon_name', 'name', 'email', 'phone', 'size', 'created_at', 'is_contacted')
    list_filter = ('is_contacted', 'size', 'created_at')
    search_fields = ('salon_name', 'name', 'email', 'phone')
    readonly_fields = ('created_at',)
    list_editable = ('is_contacted',)
    
    fieldsets = (
        ('Kontaktinformasjon', {
            'fields': ('name', 'salon_name', 'email', 'phone', 'size')
        }),
        ('Henvendelsen', {
            'fields': ('message', 'is_contacted')
        }),
        ('Metadata', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )


@admin.register(StripeEvent)
class StripeEventAdmin(admin.ModelAdmin):
    list_display = ('event_type', 'event_id', 'created_at')
    list_filter = ('event_type', 'created_at')
    search_fields = ('event_id', 'event_type')
    readonly_fields = ('event_id', 'event_type', 'created_at')
    ordering = ('-created_at',)
    
    def has_add_permission(self, request):
        return False  # Hindrer manuell opprettelse


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = (
        'salon_name', 'contact_email', 'plan', 'status', 
        'is_active_badge', 'environment_link', 'created_at'
    )
    list_filter = ('status', 'plan', 'created_at')
    search_fields = ('salon_name', 'contact_email', 'external_customer_id', 'external_subscription_id')
    readonly_fields = ('created_at', 'external_customer_id', 'external_subscription_id')
    
    fieldsets = (
        ('Salong', {
            'fields': ('salon_name', 'contact_email', 'plan')
        }),
        ('Stripe', {
            'fields': ('status', 'external_customer_id', 'external_subscription_id')
        }),
        ('Abonnement', {
            'fields': ('trial_ends_at',)
        }),
        ('Railway-miljø (isolert server)', {
            'fields': ('environment_url', 'railway_app_id', 'railway_db_id'),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )

    @admin.display(description='Aktiv?', boolean=True)
    def is_active_badge(self, obj):
        return obj.is_active()

    @admin.display(description='Miljø-URL')
    def environment_link(self, obj):
        if obj.environment_url:
            return format_html('<a href="{}" target="_blank">Åpne →</a>', obj.environment_url)
        return '–'