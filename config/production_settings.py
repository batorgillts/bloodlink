"""HTTPS deployment behind the private Caddy -> Gunicorn connection."""
import os
import re

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403

DEBUG = False
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5 or SECRET_KEY.startswith("dev-only-"):
    raise ImproperlyConfigured("Set a unique SECRET_KEY of at least 50 characters.")

SITE_HOST = os.environ.get("SITE_HOST", "").strip().lower()
if not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+"
                    r"[a-z]{2,63}", SITE_HOST):
    raise ImproperlyConfigured("SITE_HOST must be a public hostname without a scheme or path.")
ALLOWED_HOSTS = [SITE_HOST, "127.0.0.1", "localhost"]
CSRF_TRUSTED_ORIGINS = [f"https://{SITE_HOST}"]
CORS_ALLOWED_ORIGINS = []
CORS_ALLOW_ALL_ORIGINS = False

database_url = os.environ.get("DATABASE_URL", "")
if not database_url.startswith(("postgres://", "postgresql://")):
    raise ImproperlyConfigured("Production requires a PostgreSQL DATABASE_URL.")
DATABASES = {"default": dj_database_url.parse(database_url, conn_max_age=60)}
STATIC_URL = "/static/"
# Caddy sets this header and the backend has no published host port.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
