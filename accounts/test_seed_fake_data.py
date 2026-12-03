"""The fake-data command (NFR-2) must create data that follows the app's own rules."""

from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from donors.models import Donation, DonationAppointment, DonationIntervalRule, Donor
from forecasting.services import weekly_demand_forecast
from inventory.models import BloodUnit, StockThreshold
from request.models import BloodRequest, RequestEvent, Reservation


def seed(**options):
    out = StringIO()
    call_command("seed_fake_data", stdout=out, **options)
    return out.getvalue()


@override_settings(BLOODLINK_DEMO=True, DEBUG=True)
class SeedFakeDataTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(BLOODLINK_DEMO=True, DEBUG=True):
            cls.output = seed(donors=40, seed=3)

    def test_reports_what_it_added(self):
        self.assertIn("donors 40", self.output)
        self.assertEqual(Donor.objects.count(), 40)
        self.assertTrue(Donation.objects.exists())
        self.assertTrue(BloodUnit.objects.exists())
        self.assertTrue(BloodRequest.objects.exists())

    def test_donations_respect_each_types_waiting_period(self):
        interval = {
            r.donation_type: r.min_interval_days for r in DonationIntervalRule.objects.all()
        }
        last = {}
        for donation in Donation.objects.order_by("donor_id", "donation_date"):
            key = (donation.donor_id, donation.donation_type_id)
            if key in last:
                gap = (donation.donation_date - last[key]).days
                self.assertGreaterEqual(gap, interval[donation.donation_type_id])
            last[key] = donation.donation_date
        self.assertFalse(Donation.objects.filter(donation_date__gt=timezone.localdate()).exists())

    def test_units_match_their_donation_and_shelf_life(self):
        for unit in BloodUnit.objects.select_related("donation"):
            self.assertEqual(unit.blood_type, unit.donation.blood_type)
            self.assertGreater(unit.expires_at, unit.collected_at)
            self.assertLessEqual(unit.collected_at, timezone.now())

    def test_request_status_matches_its_reservations(self):
        for request in BloodRequest.objects.all():
            active = Reservation.objects.filter(request=request, released_at__isnull=True).count()
            expected = {
                "fulfilled": active == request.quantity,
                "partially_fulfilled": 0 < active < request.quantity,
                "pending": active == 0,
                "cancelled": active == 0,
            }[request.status]
            self.assertTrue(expected, f"{request.status} request {request.pk} has {active} units")
        reserved = BloodUnit.objects.filter(status=BloodUnit.Status.RESERVED)
        self.assertFalse(reserved.exclude(reservations__released_at__isnull=True).exists())

    def test_every_request_history_starts_when_it_was_logged(self):
        now = timezone.now()
        for request in BloodRequest.objects.prefetch_related("events"):
            events = list(request.events.all())
            self.assertEqual(events[0].event_type, RequestEvent.EventType.LOGGED)
            self.assertAlmostEqual(
                events[0].created_at.timestamp(), request.logged_at.timestamp(), delta=1
            )
            self.assertTrue(all(e.created_at <= now for e in events))

    def test_discarded_units_have_a_reason(self):
        for unit in BloodUnit.objects.filter(status=BloodUnit.Status.DISCARDED):
            self.assertTrue(unit.discard_reason)
            self.assertIsNotNone(unit.discarded_at)

    def test_forecast_has_enough_history(self):
        result = weekly_demand_forecast()
        self.assertEqual(result["history_status"], "ready")
        self.assertEqual(result["history_weeks_used"], 12)

    def test_dashboards_have_something_to_show(self):
        self.assertTrue(StockThreshold.objects.exists())
        self.assertTrue(
            DonationAppointment.objects.filter(status=DonationAppointment.Status.SCHEDULED).exists()
        )

    def test_running_again_adds_a_new_batch(self):
        before = Donor.objects.count()
        seed(donors=5, weeks=2, seed=9)
        self.assertEqual(Donor.objects.count(), before + 5)

    def test_extra_units_for_the_timing_check(self):
        before = BloodUnit.objects.count()
        seed(donors=1, weeks=1, extra_units=300)
        self.assertGreaterEqual(BloodUnit.objects.count() - before, 300)


class SeedFakeDataSafetyTests(TestCase):
    @override_settings(BLOODLINK_DEMO=False, DEBUG=True)
    def test_refuses_the_ordinary_database_without_dev(self):
        with self.assertRaises(CommandError):
            seed(donors=1)
        self.assertFalse(Donor.objects.exists())

    @override_settings(BLOODLINK_DEMO=False, DEBUG=True)
    def test_dev_flag_allows_the_development_database(self):
        seed(donors=2, weeks=1, dev=True)
        self.assertEqual(Donor.objects.count(), 2)

    @override_settings(BLOODLINK_DEMO=True, DEBUG=False)
    def test_refuses_when_debug_is_off(self):
        with self.assertRaises(CommandError):
            seed(donors=1)
