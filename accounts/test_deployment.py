import os
import runpy
from io import StringIO
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User


class ProductionSettingsTests(SimpleTestCase):
    def load(self, **changes):
        env = {
            "SECRET_KEY": "test-only-deployment-secret-1234567890-abcdefghijklmnopqrstuvwxyz",
            "SITE_HOST": "bloodlink.example.org",
            "DATABASE_URL": "postgres://bloodlink:secret@db:5432/bloodlink",
        }
        env.update(changes)
        with patch.dict(os.environ, env):
            return runpy.run_module("config.production_settings")

    def test_requires_postgres_and_private_secret(self):
        for change in ({"DATABASE_URL": "sqlite:///:memory:"}, {"DATABASE_URL": ""},
                       {"SECRET_KEY": ""}, {"SECRET_KEY": "a" * 64}):
            with self.subTest(change=change), self.assertRaises(ImproperlyConfigured):
                self.load(**change)

    def test_rejects_scheme_path_and_wildcard_hosts(self):
        for host in ("", "*", "https://example.org", "example.org/path", "127.0.0.1"):
            with self.subTest(host=host), self.assertRaises(ImproperlyConfigured):
                self.load(SITE_HOST=host)

    def test_https_proxy_does_not_redirect_in_a_loop(self):
        config = self.load()
        names = ("DEBUG", "ALLOWED_HOSTS", "SECURE_PROXY_SSL_HEADER", "SECURE_SSL_REDIRECT",
                 "SECURE_REDIRECT_EXEMPT", "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE")
        with override_settings(**{name: config[name] for name in names}):
            client = APIClient()
            response = client.get("/api/units/", HTTP_HOST="bloodlink.example.org")
            self.assertEqual(response.status_code, 301)
            response = client.get("/api/units/", HTTP_HOST="bloodlink.example.org",
                                  HTTP_X_FORWARDED_PROTO="https")
            self.assertEqual(response.status_code, 401)
            self.assertEqual(client.get("/api/health/", HTTP_HOST="127.0.0.1").status_code, 200)


@override_settings(BLOODLINK_DEMO=True, DEBUG=False)
class CloudDemoSeedTests(TestCase):
    def test_refuses_empty_or_invalid_password_without_writes(self):
        for password in ("", "short1", "abcdefgh", "12345678"):
            with self.subTest(password=password), patch.dict(
                os.environ, {"CLOUD_DEMO_PASSWORD": password}
            ), self.assertRaises(CommandError):
                call_command("seed_demo", stdout=StringIO())
            self.assertEqual(User.objects.count(), 0)

    def test_classroom_password_signs_in_both_cloud_demo_roles(self):
        with patch.dict(os.environ, {"CLOUD_DEMO_PASSWORD": "abc123456"}):
            call_command("seed_demo", stdout=StringIO())
        for email, role in (("donor@example.com", "donor"),
                            ("coordinator@example.com", "coordinator")):
            response = APIClient().post(
                "/api/auth/token/", {"email": email, "password": "abc123456"}
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["role"], role)

    def test_cloud_accounts_sign_in_and_rerun_preserves_passwords(self):
        password = "CloudDemoUnique2026!"
        output = StringIO()
        with patch.dict(os.environ, {"CLOUD_DEMO_PASSWORD": password}):
            call_command("seed_demo", stdout=output)
        self.assertNotIn(password, output.getvalue())
        for email in ("donor@example.com", "coordinator@example.com",
                      "donor1@bloodlink.example"):
            self.assertTrue(User.objects.get(email=email).check_password(password))
            response = APIClient().post("/api/auth/token/", {"email": email, "password": password})
            self.assertEqual(response.status_code, 200)
        count = User.objects.count()
        with patch.dict(os.environ, {"CLOUD_DEMO_PASSWORD": "DifferentCloudPassword2026!"}):
            call_command("seed_demo", stdout=StringIO())
        self.assertEqual(User.objects.count(), count)
        self.assertTrue(User.objects.get(email="coordinator@example.com").check_password(password))

    @override_settings(DEBUG=True)
    def test_local_demo_keeps_its_existing_login(self):
        call_command("seed_demo", stdout=StringIO())
        self.assertTrue(User.objects.get(email="donor@example.com").check_password("abc123456"))

    @override_settings(BLOODLINK_DEMO=False)
    def test_ordinary_production_settings_cannot_seed(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())
        self.assertEqual(User.objects.count(), 0)
