import os
import runpy
import sys
from datetime import datetime, timedelta, timezone
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from donors.models import Donation, DonationAppointment, Donor
from donors.repository import deactivate_donor
from forecasting.services import weekly_demand_forecast
from inventory.models import BloodUnit, StockThreshold
from request.models import BloodRequest, RequestEvent, Reservation

MODELS = (User, Donor, Donation, BloodUnit, BloodRequest, RequestEvent,
          Reservation, DonationAppointment, StockThreshold)
PASSWORD = "CloudImport2026!"


def snapshot():
    return {model: {row["id"]: row for row in model.objects.values()} for model in MODELS}


class CloudImportSettingsTests(SimpleTestCase):
    def test_cloud_settings_keep_debug_off_postgres_and_https(self):
        with patch.dict(sys.modules), patch.dict(os.environ, {
            "SECRET_KEY": "test-only-cloud-import-1234567890-abcdefghijklmnopqrstuvwxyz",
            "SITE_HOST": "bloodlink.example.org",
            "DATABASE_URL": "postgres://bloodlink:test@db:5432/bloodlink",
            "DEBUG": "True",
        }):
            sys.modules.pop("config.production_settings", None)
            config = runpy.run_module("config.cloud_demo_settings")
        self.assertFalse(config["DEBUG"])
        self.assertTrue(config["BLOODLINK_DEMO"])
        self.assertTrue(config["BLOODLINK_CLOUD_DEMO"])
        self.assertTrue(config["SECURE_SSL_REDIRECT"])
        self.assertEqual(config["DATABASES"]["default"]["ENGINE"], "django.db.backends.postgresql")


@override_settings(DEBUG=False, BLOODLINK_DEMO=True, BLOODLINK_CLOUD_DEMO=True)
class CloudFakeDataTests(TestCase):
    def seed(self, **options):
        output = StringIO()
        call_command("seed_fake_data", stdout=output, **{"donors": 12, **options})
        return output.getvalue()

    def test_requires_explicit_cloud_settings_even_with_dev_and_password(self):
        for demo, cloud in ((False, False), (True, False), (False, True)):
            with self.subTest(demo=demo, cloud=cloud), override_settings(
                BLOODLINK_DEMO=demo, BLOODLINK_CLOUD_DEMO=cloud
            ), patch.dict(os.environ, {"CLOUD_DEMO_PASSWORD": PASSWORD}):
                with self.assertRaises(CommandError):
                    self.seed(dev=True)
                self.assertEqual(User.objects.count(), 0)

    def test_rejects_missing_or_invalid_password_before_writing(self):
        for password in ("", "short1", "abcdefgh", "12345678"):
            with self.subTest(password=password), patch.dict(
                os.environ, {"CLOUD_DEMO_PASSWORD": password}
            ), self.assertRaises(CommandError):
                self.seed()
            self.assertEqual(User.objects.count(), 0)

    def test_cloud_import_sets_new_passwords_and_provides_forecast_history(self):
        with patch.dict(os.environ, {"CLOUD_DEMO_PASSWORD": PASSWORD}):
            output = self.seed(weeks=13)
        self.assertNotIn(PASSWORD, output)
        self.assertNotIn("abc123456", output)
        coordinator = User.objects.get(email="coordinator@example.com")
        donor = Donor.objects.filter(status=Donor.Status.ACTIVE).first().user
        for user in (coordinator, donor):
            self.assertTrue(user.check_password(PASSWORD))
            response = APIClient().post(
                "/api/auth/token/", {"email": user.email, "password": PASSWORD}
            )
            self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Donor.objects.exclude(status=Donor.Status.ACTIVE).filter(user__is_active=True).exists()
        )
        forecast = weekly_demand_forecast()
        self.assertEqual(forecast["history_status"], "ready")
        self.assertEqual(forecast["history_weeks_used"], 12)

    def test_existing_records_and_deleted_demo_donor_are_preserved(self):
        moment = datetime(2026, 12, 7, 17, tzinfo=timezone.utc)
        with override_settings(DEBUG=True), patch("django.utils.timezone.now", return_value=moment):
            call_command("seed_demo", stdout=StringIO())
            self.seed()
        donor = Donor.objects.select_related("user").get(user__email="donor@example.com")
        donor.user.set_password("KeepExistingPassword123!")
        donor.user.save(update_fields=["password"])
        deactivate_donor(donor)
        StockThreshold.objects.filter(blood_type="A+", component="RBC").update(minimum_units=77)
        before = snapshot()
        with patch.dict(os.environ, {"CLOUD_DEMO_PASSWORD": PASSWORD}), patch(
            "django.utils.timezone.now", return_value=moment + timedelta(minutes=1)
        ):
            self.seed(weeks=13)
        after = snapshot()
        for model, rows in before.items():
            self.assertEqual({pk: after[model].get(pk) for pk in rows}, rows, model.__name__)
        donor.refresh_from_db()
        donor.user.refresh_from_db()
        self.assertEqual(donor.status, Donor.Status.DELETED)
        self.assertFalse(donor.user.is_active)
        self.assertTrue(donor.user.check_password("KeepExistingPassword123!"))
        self.assertEqual(Donor.objects.count(), len(before[Donor]) + 12)
        response = APIClient().post(
            "/api/auth/token/", {"email": donor.user.email, "password": "KeepExistingPassword123!"}
        )
        self.assertEqual(response.status_code, 401)

    def test_failed_import_rolls_back_the_batch(self):
        User.objects.create_user("existing@example.com", "Retained123!")
        before = snapshot()
        with patch.dict(os.environ, {"CLOUD_DEMO_PASSWORD": PASSWORD}), patch(
            "accounts.management.commands.seed_fake_data.Command.make_units",
            side_effect=RuntimeError("simulated import failure"),
        ), self.assertRaisesRegex(RuntimeError, "simulated import failure"):
            self.seed()
        self.assertEqual(snapshot(), before)

    def test_imports_in_the_same_second_create_separate_batches(self):
        moment = datetime(2026, 12, 7, 17, tzinfo=timezone.utc)
        with patch.dict(os.environ, {"CLOUD_DEMO_PASSWORD": PASSWORD}), patch(
            "django.utils.timezone.now", return_value=moment
        ):
            self.seed(donors=1, weeks=1, extra_units=1)
            before = snapshot()
            self.seed(donors=1, weeks=1, extra_units=1)
        self.assertEqual(Donor.objects.count(), 2)
        after = snapshot()
        for model, rows in before.items():
            self.assertEqual({pk: after[model].get(pk) for pk in rows}, rows, model.__name__)
        self.assertTrue(all(len(code) <= 32 for code in BloodUnit.objects.values_list(
            "unit_code", flat=True
        )))

    def test_shared_classroom_password_remains_accepted(self):
        with patch.dict(os.environ, {"CLOUD_DEMO_PASSWORD": "abc123456"}):
            self.seed(donors=1, weeks=1)
        self.assertTrue(User.objects.get(email="coordinator@example.com").check_password("abc123456"))
