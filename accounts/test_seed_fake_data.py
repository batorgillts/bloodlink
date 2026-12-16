"""The fake-data command (NFR-2) must create data that follows the app's own rules."""

from collections import defaultdict
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from donors.appointments import validate_booking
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


FIXED_CLOCKS = [
    # The exact cases reproduced in the PR review, plus one more seed.
    (datetime(2026, 12, 5, 17, 0, tzinfo=dt_timezone.utc), {}),
    (datetime(2026, 12, 5, 14, 16, tzinfo=dt_timezone.utc), {}),
    (datetime(2026, 12, 5, 17, 16, tzinfo=dt_timezone.utc), {"donors": 40, "seed": 8}),
    (datetime(2026, 3, 8, 6, 30, tzinfo=dt_timezone.utc), {"donors": 120, "seed": 21}),
]


@override_settings(BLOODLINK_DEMO=True, DEBUG=True)
class FixedClockRegressionTests(TestCase):
    """Review feedback on the fake-data PR: rules that must hold at any clock time."""

    def run_at(self, moment, options):
        with mock.patch("django.utils.timezone.now", return_value=moment):
            seed(**options)

    def check_rules(self, now):
        """Collect every broken rule, so one failure does not hide the others."""
        broken = []
        # 1. Scheduled appointments pass the real booking rules on their own date.
        for appointment in DonationAppointment.objects.filter(
            status=DonationAppointment.Status.SCHEDULED
        ).select_related("donor", "donation_type"):
            try:
                validate_booking(
                    appointment.donor,
                    appointment.donation_type,
                    appointment.scheduled_at,
                    now,
                    exclude_id=appointment.pk,
                )
            except ValidationError:
                broken.append("appointment before the donor is eligible")
        # 2. A unit's reservations never overlap; 3. each is inside the unit's life.
        by_unit = defaultdict(list)
        for reservation in Reservation.objects.select_related("unit"):
            unit = reservation.unit
            if not unit.collected_at <= reservation.reserved_at < unit.expires_at:
                broken.append("reservation outside the unit's life (after expiry)")
            by_unit[unit.pk].append(reservation)
        for reservations in by_unit.values():
            reservations.sort(key=lambda r: r.reserved_at)
            for earlier, later in zip(reservations, reservations[1:], strict=False):
                if earlier.released_at is None or earlier.released_at > later.reserved_at:
                    broken.append("overlapping reservations on one unit")
        # 4. Nothing happens after now.
        future = {
            "history event": RequestEvent.objects.filter(created_at__gt=now),
            "request": BloodRequest.objects.filter(logged_at__gt=now),
            "reservation": Reservation.objects.filter(reserved_at__gt=now),
            "release": Reservation.objects.filter(released_at__gt=now),
            "discard": BloodUnit.objects.filter(discarded_at__gt=now),
            "collection": BloodUnit.objects.filter(collected_at__gt=now),
            "completed appointment": DonationAppointment.objects.filter(completed_at__gt=now),
            "cancelled appointment": DonationAppointment.objects.filter(cancelled_at__gt=now),
        }
        broken += [f"{name} in the future" for name, rows in future.items() if rows.exists()]
        # 5. Request status follows its active reservations.
        for request in BloodRequest.objects.all():
            active = request.reservations.filter(released_at__isnull=True).count()
            fits = {
                "fulfilled": active == request.quantity,
                "partially_fulfilled": 0 < active < request.quantity,
                "pending": active == 0,
                "cancelled": active == 0,
            }[request.status]
            if not fits:
                broken.append("request status does not match its reservations")
        # 6. Withdrawn and deleted donors cannot sign in.
        inactive = Donor.objects.exclude(status=Donor.Status.ACTIVE)
        if inactive.filter(user__is_active=True).exists():
            broken.append("withdrawn or deleted donor can sign in")
        self.assertEqual(sorted(set(broken)), [])

    # One test per clock, so each starts from an empty database.
    def test_review_case_appointments_and_expiry_at_17_00_utc(self):
        self.run_and_check(*FIXED_CLOCKS[0])

    def test_review_case_overlapping_reservations_at_14_16_utc(self):
        self.run_and_check(*FIXED_CLOCKS[1])

    def test_review_case_future_events_at_17_16_utc_seed_8(self):
        self.run_and_check(*FIXED_CLOCKS[2])

    def test_rules_hold_in_another_season_and_seed(self):
        self.run_and_check(*FIXED_CLOCKS[3])

    def run_and_check(self, moment, options):
        self.run_at(moment, options)
        self.check_rules(moment)

    def test_just_logged_request_has_no_future_steps(self):
        """Boundary: a request logged a minute before now keeps only its Logged event."""
        moment = datetime(2026, 12, 5, 17, 16, tzinfo=dt_timezone.utc)
        self.run_at(moment, {"donors": 40, "seed": 8})
        newest = BloodRequest.objects.order_by("-logged_at").first()
        self.assertGreater(newest.logged_at, moment - timedelta(hours=2))
        events = list(newest.events.values_list("event_type", flat=True))
        if newest.status == BloodRequest.Status.PENDING:
            self.assertNotIn(RequestEvent.EventType.RESERVED, events)
        self.assertFalse(newest.events.filter(created_at__gt=moment).exists())
