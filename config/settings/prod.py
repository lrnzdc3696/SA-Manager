from decouple import config
from .base import *  # noqa

DEBUG = False

# DB_ENGINE=sqlite (default) or postgres — SQLite is a perfectly fine choice
# for a single-clinic deployment; switch to Postgres only if you outgrow it
# (see docs/SETUP.md).
if config("DB_ENGINE", default="sqlite") == "postgres":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": config("POSTGRES_DB"),
            "USER": config("POSTGRES_USER"),
            "PASSWORD": config("POSTGRES_PASSWORD"),
            "HOST": config("POSTGRES_HOST", default="127.0.0.1"),
            "PORT": config("POSTGRES_PORT", default="5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# Server PC only serves the clinic's own LAN — CORS kept tight.
CORS_ALLOW_ALL_ORIGINS = False

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_SECURE = False   # LAN is plain HTTP (http://SA-system.local); set True if TLS is added later
CSRF_COOKIE_SECURE = False

# Static files are served directly by WhiteNoise (via waitress) — no nginx/IIS
# needed. Requires `python manage.py collectstatic` to have been run.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
