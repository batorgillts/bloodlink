"""Fill a demo or development database with realistic synthetic data (NFR-2).

    python manage.py seed_fake_data --settings=config.demo_settings
    python manage.py seed_fake_data --dev            # ordinary development database

Everything is fake (Faker) and follows the app's own rules:
- donations respect each donation type's waiting period;
- blood units come from those donations, with the donor's blood type, and expire
  on each component's shelf life;
- requests cover the last 13 weeks, so the weekly forecast has 12 complete weeks;
- older requests are matched with compatible units (CompatibilityRule), reserved,
  fulfilled, partly fulfilled or cancelled, and every step is written to the
  append-only request history with its real time;
- some expired units are discarded with the reason Expired, a few as damaged or
  failed testing;
- low-stock thresholds and donation appointments give the dashboards something to show.

Running it again adds a new batch beside the old one; nothing is changed or deleted.
"""

import random
from collections import defaultdict
from datetime import datetime, time, timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from faker import Faker

from accounts.models import User
from donors.models import Donation, DonationAppointment, DonationIntervalRule, Donor
from inventory.models import BloodUnit, CompatibilityRule, ShelfLifeRule, StockThreshold
from request.models import BloodRequest, RequestEvent, Reservation

from .seed_demo import PASSWORD

# Approximate share of each blood type among donors (US population).
BLOOD_TYPE_SHARE = {
    "O+": 38,
    "A+": 34,
    "B+": 9,
    "O-": 7,
    "A-": 6,
    "AB+": 3,
    "B-": 2,
    "AB-": 1,
}
DONATION_TYPE_SHARE = {
    "whole_blood": 60,
    "platelets": 15,
    "plasma": 15,
    "red_blood_cells": 7,
    "double_red_cells": 3,
}
VOLUME_ML = {
    "whole_blood": (450, 500),
    "platelets": (200, 300),
    "plasma": (600, 800),
    "red_blood_cells": (225, 250),
    "double_red_cells": (440, 480),
}
# Weekly requests per component before blood-type weighting, and their growth per week.
WEEKLY_REQUESTS = {"RBC": 14, "PLASMA": 6, "PLATELETS": 7}
WEEKLY_GROWTH = {"RBC": 0.03, "PLASMA": 0.01, "PLATELETS": 0.02}
DEFAULT_THRESHOLDS = {
    ("O+", "RBC"): 8,
    ("A+", "RBC"): 8,
    ("O-", "RBC"): 6,
    ("B+", "RBC"): 3,
    ("A-", "RBC"): 3,
    ("AB+", "RBC"): 2,
    ("O-", "PLATELETS"): 2,
    ("A+", "PLATELETS"): 2,
    ("AB+", "PLASMA"): 2,
    ("AB-", "PLASMA"): 1,
}


def weighted(rng, shares):
    return rng.choices(list(shares), weights=list(shares.values()))[0]


class Command(BaseCommand):
    help = "Add realistic synthetic donors, donations, units, requests and history."

    def add_arguments(self, parser):
        parser.add_argument(
            "--donors", type=int, default=300, help="Donors to create (default 300)."
        )
        parser.add_argument(
            "--weeks",
            type=int,
            default=13,
            help="Weeks of request history, including this week (default 13 = 12 complete).",
        )
        parser.add_argument(
            "--extra-units",
            type=int,
            default=0,
            help="Extra available units without a donation, e.g. 10000 for the NFR-4 timing check.",
        )
        parser.add_argument(
            "--seed", type=int, default=42, help="Random seed (same seed, same shape)."
        )
        parser.add_argument(
            "--dev",
            action="store_true",
            help="Allow the ordinary development database (never when DEBUG is off).",
        )

    def handle(self, *args, **options):
        demo = getattr(settings, "BLOODLINK_DEMO", False)
        if not demo and not options["dev"]:
            raise CommandError(
                "Use --settings=config.demo_settings, "
                "or add --dev to fill the development database."
            )
        if not settings.DEBUG:
            raise CommandError("Refusing to add fake data while DEBUG is off.")
        if options["donors"] < 1 or options["weeks"] < 1 or options["extra_units"] < 0:
            raise CommandError("--donors and --weeks must be at least 1; --extra-units 0 or more.")

        self.rng = random.Random(options["seed"])
        self.fake = Faker("en_US")
        self.fake.seed_instance(options["seed"])
        self.now = timezone.now()
        self.today = timezone.localdate()
        # A batch tag keeps codes and emails unique when the command runs again.
        self.tag = self.now.strftime("%y%m%d%H%M%S")

        with transaction.atomic():
            self.coordinators = self.make_coordinators()
            donors = self.make_donors(options["donors"])
            donations = self.make_donations(donors, options["weeks"])
            this_monday = self.today - timedelta(days=self.today.weekday())
            self.history_start = timezone.make_aware(
                datetime.combine(this_monday - timedelta(weeks=options["weeks"] - 1), time.min)
            )
            units = self.make_units(donations)
            counts = self.make_requests(units, options["weeks"])
            discarded = self.discard_some(units)
            thresholds = self.make_thresholds()
            appointments = self.make_appointments(donors, donations, units)
            extra = self.make_extra_units(options["extra_units"])

        self.stdout.write(self.style.SUCCESS(f"Fake data batch {self.tag} added:"))
        self.stdout.write(
            f"  donors {len(donors)}, donations {len(donations)}, blood units {len(units)}"
        )
        self.stdout.write(
            f"  requests {counts['requests']} (fulfilled {counts['fulfilled']}, partly "
            f"{counts['partially_fulfilled']}, pending {counts['pending']}, cancelled "
            f"{counts['cancelled']}), reservations {counts['reservations']}"
        )
        self.stdout.write(
            f"  discarded units {discarded}, new thresholds {thresholds}, "
            f"appointments {appointments}, extra units {extra}"
        )
        self.stdout.write(
            f"Sign in as coordinator@example.com / {PASSWORD}. Fake donors use the same password."
        )

    # ---- people -------------------------------------------------------------------------

    def make_coordinators(self):
        coordinator, created = User.objects.get_or_create(
            email="coordinator@example.com", defaults={"role": User.Role.COORDINATOR}
        )
        if created:
            coordinator.set_password(PASSWORD)
            coordinator.save(update_fields=["password"])
        others = []
        for n in (1, 2):
            user, created = User.objects.get_or_create(
                email=f"coordinator{n}@bloodlink.example", defaults={"role": User.Role.COORDINATOR}
            )
            if created:
                user.set_password(PASSWORD)
                user.save(update_fields=["password"])
            others.append(user)
        return [coordinator, *others]

    def make_donors(self, count):
        password = make_password(PASSWORD)  # hash once; hashing per user is slow
        users = User.objects.bulk_create(
            [
                User(
                    email=f"donor-{self.tag}-{i:04d}@bloodlink.example",
                    role=User.Role.DONOR,
                    password=password,
                )
                for i in range(count)
            ]
        )
        if any(user.pk is None for user in users):  # databases that don't return ids
            users = list(
                User.objects.filter(email__startswith=f"donor-{self.tag}-").order_by("email")
            )
        donors = []
        for user in users:
            area = self.rng.choice(["212", "347", "646", "718", "917"])
            status = self.rng.choices(
                [Donor.Status.ACTIVE, Donor.Status.WITHDRAWN, Donor.Status.DELETED],
                weights=[92, 5, 3],
            )[0]
            donors.append(
                Donor(
                    user=user,
                    full_name=self.fake.name(),
                    date_of_birth=self.fake.date_of_birth(minimum_age=18, maximum_age=65),
                    blood_type=weighted(self.rng, BLOOD_TYPE_SHARE),
                    phone=f"{area}555{self.rng.randint(0, 9999):04d}",
                    status=status,
                )
            )
        donors = Donor.objects.bulk_create(donors)
        if any(donor.pk is None for donor in donors):
            donors = list(Donor.objects.filter(user__in=users).order_by("user__email"))
        return donors

    # ---- donations ----------------------------------------------------------------------

    def make_donations(self, donors, weeks):
        rules = {r.donation_type: r for r in DonationIntervalRule.objects.all()}
        types = {t: s for t, s in DONATION_TYPE_SHARE.items() if t in rules}
        start = self.today - timedelta(days=weeks * 7 + 180)
        donations = []
        for donor in donors:
            # Walk forward in time; each gap is at least the previous type's waiting
            # period, so every donation would pass US-09's interval check.
            day = start + timedelta(days=self.rng.randint(0, 120))
            while day <= self.today:
                donation_type = weighted(self.rng, types)
                low, high = VOLUME_ML[donation_type]
                donations.append(
                    Donation(
                        donor=donor,
                        donation_type=rules[donation_type],
                        donation_date=day,
                        blood_type=donor.blood_type,
                        volume_ml=self.rng.randint(low, high),
                        recorded_by=self.rng.choice(self.coordinators),
                    )
                )
                day += timedelta(
                    days=rules[donation_type].min_interval_days + self.rng.randint(0, 40)
                )
        return Donation.objects.bulk_create(donations)

    # ---- blood units --------------------------------------------------------------------

    def local_time(self, day, hour_from=8, hour_to=17):
        moment = time(self.rng.randint(hour_from, hour_to), self.rng.choice([0, 15, 30, 45]))
        return timezone.make_aware(datetime.combine(day, moment))

    def make_units(self, donations):
        shelf = {r.component: r.shelf_life_days for r in ShelfLifeRule.objects.all()}
        components = {
            r.donation_type: list(r.allowed_components) for r in DonationIntervalRule.objects.all()
        }
        units, n = [], 0
        for donation in donations:
            parts = list(components.get(donation.donation_type_id) or [])
            if donation.donation_type_id == "double_red_cells":
                parts = ["RBC", "RBC"]
            if donation.donation_type_id == "whole_blood" and self.rng.random() < 0.5:
                parts = [p for p in parts if p != "PLATELETS"]  # not every unit is split three ways
            collected = self.local_time(donation.donation_date)
            if collected > self.now:
                collected = self.now - timedelta(minutes=self.rng.randint(5, 120))
            for component in parts:
                expires = timezone.localtime(collected) + timedelta(days=shelf[component])
                # Keep units that existed while the request history runs, so old
                # requests had real stock to match; older ones add nothing.
                if expires < self.history_start:
                    continue
                n += 1
                units.append(
                    BloodUnit(
                        unit_code=f"FD{self.tag}-{n:05d}",
                        donation=donation,
                        blood_type=donation.blood_type,
                        component=component,
                        collected_at=collected,
                        expires_at=expires,
                        created_by=donation.recorded_by,
                    )
                )
        units = BloodUnit.objects.bulk_create(units)
        for unit in units:
            unit.created_at = unit.collected_at
        BloodUnit.objects.bulk_update(units, ["created_at"])
        return units

    # ---- requests, matching, reservations and history -----------------------------------

    def quantity(self):
        return self.rng.choices([1, 2, 3, 4], weights=[45, 35, 15, 5])[0]

    def make_requests(self, units, weeks):
        compatible = defaultdict(set)
        identical = set()
        for rule in CompatibilityRule.objects.all():
            compatible[(rule.component, rule.request_blood_type)].add(rule.unit_blood_type)
            if rule.is_identical:
                identical.add((rule.component, rule.request_blood_type, rule.unit_blood_type))
        stock = defaultdict(list)  # (component, blood type) -> units, earliest expiry first
        for unit in sorted(units, key=lambda u: u.expires_at):
            stock[(unit.component, unit.blood_type)].append(unit)

        this_week = self.today - timedelta(days=self.today.weekday())
        plan = []
        for week in range(weeks - 1, -1, -1):
            monday = this_week - timedelta(weeks=week)
            age = weeks - 1 - week
            for component, base in WEEKLY_REQUESTS.items():
                for blood_type, share in BLOOD_TYPE_SHARE.items():
                    expected = base * share / 100 * (1 + WEEKLY_GROWTH[component] * age)
                    count = int(expected) + (1 if self.rng.random() < expected % 1 else 0)
                    for _ in range(count):
                        day = monday + timedelta(days=self.rng.randint(0, 6))
                        logged = self.local_time(day, 7, 21)
                        if logged > self.now:
                            continue
                        plan.append((logged, blood_type, component, self.quantity()))
        plan.sort()

        counts = defaultdict(int)
        held = set()  # unit ids with an active reservation
        for logged, blood_type, component, quantity in plan:
            actor = self.rng.choice(self.coordinators)
            request = BloodRequest.objects.create(
                blood_type=blood_type, component=component, quantity=quantity, logged_by=actor
            )
            BloodRequest.objects.filter(pk=request.pk).update(logged_at=logged)
            events = [
                RequestEvent(
                    request=request,
                    event_type=RequestEvent.EventType.LOGGED,
                    to_status=BloodRequest.Status.PENDING,
                    created_at=logged,
                    actor=actor,
                )
            ]
            counts["requests"] += 1
            age_days = (self.now - logged).days
            # Recent requests are still waiting; older ones have been worked on.
            if age_days < 2 and self.rng.random() < 0.7:
                RequestEvent.objects.bulk_create(events)
                counts["pending"] += 1
                continue

            matched_at = logged + timedelta(minutes=self.rng.randint(5, 90))
            options = [
                u
                for bt in compatible[(component, blood_type)]
                for u in stock[(component, bt)]
                if u.pk not in held and u.collected_at <= matched_at < u.expires_at
            ]
            options.sort(
                key=lambda u: ((component, blood_type, u.blood_type) not in identical, u.expires_at)
            )
            events.append(
                RequestEvent(
                    request=request,
                    event_type=RequestEvent.EventType.MATCHED,
                    matched_unit_codes=[u.unit_code for u in options[:10]],
                    created_at=matched_at,
                    actor=actor,
                )
            )
            # About 7% of requests are cancelled while still open (a fulfilled request
            # cannot be cancelled, US-19), usually before all their units are found.
            cancel = age_days >= 2 and self.rng.random() < 0.07
            take = self.rng.randint(0, quantity - 1) if cancel else quantity
            chosen = options[:take]
            reserved_at = matched_at + timedelta(minutes=self.rng.randint(2, 30))
            reservations = []
            for unit in chosen:
                held.add(unit.pk)
                unit.status = BloodUnit.Status.RESERVED
                reservations.append(Reservation(request=request, unit=unit, reserved_by=actor))
                events.append(
                    RequestEvent(
                        request=request,
                        event_type=RequestEvent.EventType.RESERVED,
                        unit=unit,
                        created_at=reserved_at,
                        actor=actor,
                    )
                )
            status = BloodRequest.Status.PENDING
            if chosen:
                status = (
                    BloodRequest.Status.FULFILLED
                    if len(chosen) == quantity
                    else BloodRequest.Status.PARTIALLY_FULFILLED
                )
                events.append(
                    RequestEvent(
                        request=request,
                        event_type=RequestEvent.EventType.STATUS_CHANGED,
                        from_status=BloodRequest.Status.PENDING,
                        to_status=status,
                        created_at=reserved_at,
                        actor=actor,
                    )
                )

            # Cancelling releases its units back to stock, as in US-19.
            if cancel:
                cancelled_at = reserved_at + timedelta(hours=self.rng.randint(1, 30))
                if cancelled_at < self.now:
                    for reservation in reservations:
                        reservation.released_at = cancelled_at
                        reservation.release_reason = Reservation.ReleaseReason.CANCELLED
                        held.discard(reservation.unit.pk)
                        reservation.unit.status = BloodUnit.Status.AVAILABLE
                        events.append(
                            RequestEvent(
                                request=request,
                                event_type=RequestEvent.EventType.RELEASED,
                                unit=reservation.unit,
                                created_at=cancelled_at,
                                actor=actor,
                            )
                        )
                    events.append(
                        RequestEvent(
                            request=request,
                            event_type=RequestEvent.EventType.STATUS_CHANGED,
                            from_status=status,
                            to_status=BloodRequest.Status.CANCELLED,
                            created_at=cancelled_at,
                            actor=actor,
                        )
                    )
                    status = BloodRequest.Status.CANCELLED

            if reservations:
                Reservation.objects.bulk_create(reservations)
                for reservation in reservations:
                    reservation.reserved_at = reserved_at
                Reservation.objects.bulk_update(reservations, ["reserved_at"])
                BloodUnit.objects.bulk_update([r.unit for r in reservations], ["status"])
            if status != BloodRequest.Status.PENDING:
                BloodRequest.objects.filter(pk=request.pk).update(status=status)
            RequestEvent.objects.bulk_create(events)
            counts[status] += 1
            counts["reservations"] += len(reservations)
        return counts

    # ---- discards -----------------------------------------------------------------------

    def discard_some(self, units):
        changed = []
        for unit in units:
            if unit.status != BloodUnit.Status.AVAILABLE:
                continue
            if unit.expires_at <= self.now and self.rng.random() < 0.7:
                unit.discard_reason = BloodUnit.DiscardReason.EXPIRED
                unit.discarded_at = min(
                    unit.expires_at + timedelta(hours=self.rng.randint(1, 48)), self.now
                )
            elif unit.expires_at > self.now and self.rng.random() < 0.03:
                unit.discard_reason = self.rng.choice(
                    [BloodUnit.DiscardReason.DAMAGED, BloodUnit.DiscardReason.FAILED_TESTING]
                )
                unit.discarded_at = max(
                    unit.collected_at + timedelta(hours=self.rng.randint(2, 72)),
                    unit.collected_at,
                )
                unit.discarded_at = min(unit.discarded_at, self.now)
            else:
                continue
            unit.status = BloodUnit.Status.DISCARDED
            unit.discarded_by = self.rng.choice(self.coordinators)
            changed.append(unit)
        BloodUnit.objects.bulk_update(
            changed, ["status", "discard_reason", "discarded_at", "discarded_by"]
        )
        return len(changed)

    # ---- thresholds and appointments ----------------------------------------------------

    def make_thresholds(self):
        created = 0
        for (blood_type, component), minimum in DEFAULT_THRESHOLDS.items():
            _, was_created = StockThreshold.objects.get_or_create(
                blood_type=blood_type,
                component=component,
                defaults={"minimum_units": minimum, "updated_by": self.coordinators[0]},
            )
            created += was_created
        return created

    def make_appointments(self, donors, donations, units):
        active = [d for d in donors if d.status == Donor.Status.ACTIVE]
        rules = {r.donation_type: r for r in DonationIntervalRule.objects.all()}
        appointments = []
        # Completed appointments point at a real recent donation and one of its units.
        unit_by_donation = {}
        for unit in units:
            unit_by_donation.setdefault(unit.donation_id, unit)
        recent = [
            d
            for d in donations
            if d.donation_date >= self.today - timedelta(days=30) and d.pk in unit_by_donation
        ]
        for donation in self.rng.sample(recent, min(15, len(recent))):
            scheduled = self.local_time(donation.donation_date, 8, 15)
            appointments.append(
                DonationAppointment(
                    donor=donation.donor,
                    donation_type=donation.donation_type,
                    scheduled_at=scheduled,
                    status=DonationAppointment.Status.COMPLETED,
                    started_at=scheduled,
                    started_by=donation.recorded_by,
                    completed_at=scheduled + timedelta(minutes=50),
                    donation=donation,
                    unit=unit_by_donation[donation.pk],
                )
            )
        for donor in self.rng.sample(active, min(25, len(active))):
            day = self.today + timedelta(days=self.rng.randint(1, 21))
            appointments.append(
                DonationAppointment(
                    donor=donor,
                    donation_type=rules["whole_blood"],
                    scheduled_at=self.local_time(day, 8, 16),
                )
            )
        for donor in self.rng.sample(active, min(6, len(active))):
            day = self.today - timedelta(days=self.rng.randint(1, 20))
            appointments.append(
                DonationAppointment(
                    donor=donor,
                    donation_type=rules["plasma"],
                    scheduled_at=self.local_time(day, 8, 16),
                    status=DonationAppointment.Status.CANCELLED,
                    cancelled_at=self.local_time(day - timedelta(days=1), 8, 20),
                    cancellation_reason=DonationAppointment.CancellationReason.DONOR,
                    cancelled_by=donor.user,
                )
            )
        DonationAppointment.objects.bulk_create(appointments)
        return len(appointments)

    def make_extra_units(self, count):
        if not count:
            return 0
        shelf = {r.component: r.shelf_life_days for r in ShelfLifeRule.objects.all()}
        units = []
        for n in range(count):
            component = self.rng.choices(["RBC", "PLASMA", "PLATELETS"], weights=[60, 25, 15])[0]
            collected = self.now - timedelta(hours=self.rng.randint(1, (shelf[component] - 1) * 24))
            units.append(
                BloodUnit(
                    unit_code=f"FX{self.tag}-{n:05d}",
                    blood_type=weighted(self.rng, BLOOD_TYPE_SHARE),
                    component=component,
                    collected_at=collected,
                    expires_at=timezone.localtime(collected) + timedelta(days=shelf[component]),
                    created_by=self.coordinators[0],
                )
            )
        BloodUnit.objects.bulk_create(units, batch_size=1000)
        return count
