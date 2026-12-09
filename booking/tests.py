import io
from datetime import datetime, time, timedelta

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .availability import slots_for_range
from .models import Booking, Notification, Salon, Service, Stylist, StylistService, TimeOff, WorkingHours
from .services import SlotUnavailable, cancel_booking, confirm_booking, reserve_slot


def next_weekday(weekday):
    day = timezone.localdate() + timedelta(days=2)
    while day.weekday() != weekday:
        day += timedelta(days=1)
    return day


def at(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


class BaseCase(TestCase):
    def setUp(self):
        self.salon = Salon.objects.create(
            name="Testsalong", slug="test", address="Gata 1", postal_code="0150", city="Oslo",
            phone="22 00 00 00", email="salong@example.com",
        )
        self.cut = Service.objects.create(salon=self.salon, category="Klipp", name="Klipp", duration_minutes=60, price_nok=800)
        self.short = Service.objects.create(salon=self.salon, category="Klipp", name="Kant", duration_minutes=30, price_nok=300)
        self.stylist = Stylist.objects.create(salon=self.salon, name="Kari Nordmann")
        StylistService.objects.create(stylist=self.stylist, service=self.cut)
        StylistService.objects.create(stylist=self.stylist, service=self.short, price_nok=350)
        self.monday = next_weekday(0)
        WorkingHours.objects.create(stylist=self.stylist, weekday=0, start=time(9), end=time(12))
        WorkingHours.objects.create(stylist=self.stylist, weekday=0, start=time(12, 30), end=time(15))


class AvailabilityTests(BaseCase):
    def slots(self, service, day=None):
        day = day or self.monday
        offer = StylistService.objects.get(stylist=self.stylist, service=service)
        return slots_for_range(self.stylist, offer.effective_minutes, day, day)[day]

    def test_half_hour_slots_and_lunch_break(self):
        starts = [timezone.localtime(s).strftime("%H:%M") for s in self.slots(self.short)]
        self.assertEqual(starts[0], "09:00")
        self.assertIn("11:30", starts)
        self.assertNotIn("12:00", starts)
        self.assertIn("12:30", starts)
        self.assertEqual(len(starts), 6 + 5)

    def test_long_treatment_cannot_cross_the_break(self):
        starts = [timezone.localtime(s).strftime("%H:%M") for s in self.slots(self.cut)]
        self.assertIn("11:00", starts)
        self.assertNotIn("11:30", starts)
        self.assertIn("14:00", starts)
        self.assertNotIn("14:30", starts)

    def test_booking_blocks_overlapping_slots(self):
        reserve_slot(self.cut, self.stylist, at(self.monday, 10))
        starts = [timezone.localtime(s).strftime("%H:%M") for s in self.slots(self.short)]
        self.assertNotIn("10:00", starts)
        self.assertNotIn("10:30", starts)
        self.assertIn("09:30", starts)
        self.assertIn("11:00", starts)
        long_starts = [timezone.localtime(s).strftime("%H:%M") for s in self.slots(self.cut)]
        self.assertNotIn("09:30", long_starts)
        self.assertIn("09:00", long_starts)

    def test_time_off_removes_the_day(self):
        TimeOff.objects.create(stylist=self.stylist, start_date=self.monday, end_date=self.monday)
        self.assertEqual(self.slots(self.short), [])

    def test_expired_hold_frees_the_slot(self):
        booking = reserve_slot(self.cut, self.stylist, at(self.monday, 10))
        Booking.objects.filter(pk=booking.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        starts = [timezone.localtime(s).strftime("%H:%M") for s in self.slots(self.short)]
        self.assertIn("10:00", starts)

    def test_minimum_notice(self):
        self.salon.min_notice_hours = 24 * 30
        self.salon.save()
        self.assertEqual(self.slots(self.short), [])


class ServiceTests(BaseCase):
    def test_double_booking_is_refused(self):
        reserve_slot(self.cut, self.stylist, at(self.monday, 10))
        with self.assertRaises(SlotUnavailable):
            reserve_slot(self.short, self.stylist, at(self.monday, 10, 30))

    def test_stylist_price_override_is_used(self):
        booking = reserve_slot(self.short, self.stylist, at(self.monday, 9))
        self.assertEqual(booking.price_nok, 350)
        self.assertEqual(booking.duration_minutes, 30)
        self.assertEqual(booking.end - booking.start, timedelta(minutes=30))

    def test_confirmation_queues_email_sms_and_salon_notice(self):
        booking = reserve_slot(self.cut, self.stylist, at(self.monday, 10))
        booking.customer_name, booking.customer_email, booking.customer_phone = "Ola Hansen", "ola@example.com", "+4791234567"
        booking.save()
        confirm_booking(booking, "mock", "MOCK-1")
        kinds = sorted(Notification.objects.values_list("channel", "recipient"))
        self.assertEqual(kinds, [("email", "ola@example.com"), ("email", "salong@example.com"), ("sms", "+4791234567")])
        sms = Notification.objects.get(channel="sms")
        self.assertIn("Testsalong", sms.body)
        self.assertIn(booking.reference, sms.body)

    def test_cancel_marks_refund_and_queues_notices(self):
        booking = reserve_slot(self.cut, self.stylist, at(self.monday, 10))
        booking.customer_name, booking.customer_email, booking.customer_phone = "Ola", "ola@example.com", "+4791234567"
        booking.save()
        confirm_booking(booking, "mock", "MOCK-1")
        cancel_booking(booking)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.CANCELLED)
        self.assertEqual(booking.payment_status, Booking.REFUND_DUE)
        self.assertTrue(Notification.objects.filter(kind="cancellation", channel="sms").exists())


class FlowTests(BaseCase):
    def test_full_flow_from_salon_to_confirmation(self):
        home = self.client.get("/")
        self.assertRedirects(home, reverse("booking:salon", args=[self.salon.slug]))
        self.assertContains(self.client.get(reverse("booking:salon", args=[self.salon.slug])), "Klipp")

        stylist_page = self.client.get(reverse("booking:stylist", args=[self.salon.slug, self.cut.pk]))
        self.assertContains(stylist_page, "Kari Nordmann")

        time_url = reverse("booking:time", args=[self.salon.slug, self.cut.pk, self.stylist.pk])
        page = self.client.get(f"{time_url}?fra={self.monday:%Y-%m-%d}&dato={self.monday:%Y-%m-%d}")
        self.assertContains(page, f"{self.monday:%Y-%m-%d}T10:00")

        response = self.client.post(time_url, {"slot": f"{self.monday:%Y-%m-%d}T10:00"})
        booking = Booking.objects.get()
        details_url = reverse("booking:details", args=[booking.reference])
        self.assertRedirects(response, details_url)

        bad = self.client.post(details_url, {"name": "Ola", "email": "ola@example.com", "phone": "123", "accept": "on"})
        self.assertContains(bad, "norsk mobilnummer")

        good = self.client.post(details_url, {
            "name": "Ola Hansen", "email": "ola@example.com", "phone": "912 34 567", "accept": "on",
        })
        pay_url = reverse("booking:payment", args=[booking.reference])
        self.assertRedirects(good, pay_url)
        self.assertContains(self.client.get(pay_url), "Betal")

        done = self.client.post(pay_url, {"method": "vipps"})
        self.assertRedirects(done, reverse("booking:confirmation", args=[booking.reference]))
        booking.refresh_from_db()
        self.assertEqual((booking.status, booking.payment_status), ("confirmed", "paid"))
        self.assertEqual(booking.customer_phone, "+4791234567")

        self.assertContains(self.client.get(done.url), "Ola")
        ics = self.client.get(reverse("booking:ics", args=[booking.reference]))
        self.assertContains(ics, "BEGIN:VEVENT")

        call_command("send_notifications", stdout=io.StringIO())
        self.assertEqual(len(mail.outbox), 2)
        self.assertFalse(Notification.objects.filter(status="queued").exists())
        customer_mail = next(m for m in mail.outbox if m.to == ["ola@example.com"])
        self.assertTrue(customer_mail.alternatives)

    def test_taken_slot_shows_message(self):
        time_url = reverse("booking:time", args=[self.salon.slug, self.cut.pk, self.stylist.pk])
        self.client.post(time_url, {"slot": f"{self.monday:%Y-%m-%d}T10:00"})
        other = self.client.__class__()
        response = other.post(time_url, {"slot": f"{self.monday:%Y-%m-%d}T10:30"}, follow=True)
        self.assertContains(response, "ble nettopp tatt")
        self.assertEqual(Booking.objects.count(), 1)

    def test_expired_hold_redirects_and_blocks_payment(self):
        booking = reserve_slot(self.cut, self.stylist, at(self.monday, 10))
        booking.customer_email = "ola@example.com"
        booking.save()
        Booking.objects.filter(pk=booking.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        response = self.client.post(reverse("booking:payment", args=[booking.reference]), {"method": "vipps"})
        self.assertRedirects(response, reverse("booking:expired", args=[booking.reference]))
        self.assertContains(self.client.get(response.url), "utløpt")
        booking.refresh_from_db()
        self.assertNotEqual(booking.status, Booking.CONFIRMED)

    def test_reminders_are_queued_once(self):
        tomorrow = timezone.localdate() + timedelta(days=1)
        booking = Booking.objects.create(
            salon=self.salon, stylist=self.stylist, service=self.cut, start=at(tomorrow, 10), end=at(tomorrow, 11),
            duration_minutes=60, price_nok=800, status=Booking.CONFIRMED, payment_status=Booking.PAID,
            customer_name="Ola", customer_email="ola@example.com", customer_phone="+4791234567",
            expires_at=timezone.now(),
        )
        null = io.StringIO()
        call_command("queue_reminders", stdout=null)
        call_command("queue_reminders", stdout=null)
        self.assertEqual(Notification.objects.filter(booking=booking, kind="reminder").count(), 2)
