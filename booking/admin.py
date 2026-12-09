from django.contrib import admin, messages

from .models import Booking, Notification, Salon, Service, Stylist, StylistService, TimeOff, WorkingHours
from .services import cancel_booking


@admin.register(Salon)
class SalonAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "email", "active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("name", "salon", "category", "duration_minutes", "price_nok", "active")
    list_filter = ("salon", "category", "active")
    search_fields = ("name",)


class StylistServiceInline(admin.TabularInline):
    model = StylistService
    extra = 1


class WorkingHoursInline(admin.TabularInline):
    model = WorkingHours
    extra = 1


class TimeOffInline(admin.TabularInline):
    model = TimeOff
    extra = 0


@admin.register(Stylist)
class StylistAdmin(admin.ModelAdmin):
    list_display = ("name", "salon", "title", "active")
    list_filter = ("salon", "active")
    inlines = [StylistServiceInline, WorkingHoursInline, TimeOffInline]


@admin.action(description="Avbestill valgte bestillinger")
def cancel_selected(modeladmin, request, queryset):
    for booking in queryset:
        cancel_booking(booking)
    messages.success(request, f"{queryset.count()} bestilling(er) avbestilt. Betalte bestillinger er merket for refusjon.")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("reference", "start", "salon", "stylist", "service", "customer_name", "status", "payment_status")
    list_filter = ("salon", "stylist", "status", "payment_status")
    search_fields = ("reference", "customer_name", "customer_email", "customer_phone")
    date_hierarchy = "start"
    actions = [cancel_selected]
    readonly_fields = ("reference", "created_at", "paid_at")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "channel", "kind", "recipient", "status")
    list_filter = ("channel", "kind", "status")
    search_fields = ("recipient", "body")
