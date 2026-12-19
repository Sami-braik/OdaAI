"""Settings shared by every environment. SQL Server is the only database."""

from pathlib import Path

import environ

from config.settings.guards import build_database_settings, require

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
_ENV_FILE = BASE_DIR / ".env"
if _ENV_FILE.is_file():
    # Never overrides variables already present in the process environment.
    environ.Env.read_env(_ENV_FILE)

SECRET_KEY = require(env, "DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "apps.common",
    "apps.catalog",
    "apps.uploads",
    "apps.analyses",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# API routes are slashless and must never be redirected (POST included).
APPEND_SLASH = False

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = build_database_settings(env)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# System language (Admin, validation, API errors, logs) is English and LTR.
# Catalog content stored in the database is Arabic; see README "Language policy".
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    # Deny by default. Each APIView declares its own access deliberately.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    # Errors: top-level English "message" (plus "code" and, for validation, "fields").
    "EXCEPTION_HANDLER": "apps.common.exceptions.api_exception_handler",
}


def _resolve_dir(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (BASE_DIR / path).resolve()


# Room Assistant: private photo storage and retention. Photos are never served:
# there is no URL for this directory. Relative paths resolve against BASE_DIR, and
# the default "private_media" directory is git-ignored.
PRIVATE_MEDIA_ROOT = _resolve_dir(env("PRIVATE_MEDIA_ROOT", default="private_media"))
PHOTO_TTL_HOURS = env.int("PHOTO_TTL_HOURS", default=24)
ANALYSIS_TTL_HOURS = env.int("ANALYSIS_TTL_HOURS", default=24)
PHOTO_MAX_FILES = 8
PHOTO_MAX_FILE_BYTES = env.int("PHOTO_MAX_FILE_BYTES", default=8 * 1024 * 1024)
PHOTO_MAX_REQUEST_BYTES = env.int("PHOTO_MAX_REQUEST_BYTES", default=40 * 1024 * 1024)
PHOTO_MAX_PIXELS = env.int("PHOTO_MAX_PIXELS", default=24_000_000)

# Anonymous guest identity for the Room Assistant: a signed, HttpOnly cookie
# holding a random token. Only a keyed digest of the token is stored.
GUEST_COOKIE_NAME = "oda_guest"
GUEST_COOKIE_PATH = "/api/v1/"
GUEST_COOKIE_TTL_HOURS = env.int("GUEST_COOKIE_TTL_HOURS", default=24)
GUEST_COOKIE_SECURE = env.bool("GUEST_COOKIE_SECURE", default=False)
# Unsafe Room Assistant requests must carry one of these Origin headers (CSRF
# defence for the cookie). Defaults cover the Vite dev server; add LAN origins
# (for example http://192.168.1.20:5173) when testing from a phone.
GUEST_TRUSTED_ORIGINS = env.list(
    "GUEST_TRUSTED_ORIGINS",
    default=["http://localhost:5173", "http://127.0.0.1:5173"],
)

# Optional external vision analysis (S13). Off unless every value is present
# and the guest gave explicit consent in the request (aiConsent). The key is
# read only here and never logged; there is no paid-model fallback.
AI_ENABLED = env.bool("AI_ENABLED", default=False)
AI_PROVIDER = env("AI_PROVIDER", default="").strip().lower()
AI_MODEL = env("AI_MODEL", default="").strip()
GEMINI_API_KEY = env("GEMINI_API_KEY", default="").strip()
AI_TIMEOUT_SECONDS = env.int("AI_TIMEOUT_SECONDS", default=30)
AI_MAX_IMAGES = env.int("AI_MAX_IMAGES", default=3)
AI_IMAGE_MAX_SIDE = env.int("AI_IMAGE_MAX_SIDE", default=1024)
AI_MAX_OUTPUT_TOKENS = env.int("AI_MAX_OUTPUT_TOKENS", default=4096)
# Provider calls per guest per hour and in total per day (free-tier protection).
AI_GUEST_HOURLY_LIMIT = env.int("AI_GUEST_HOURLY_LIMIT", default=5)
AI_DAILY_LIMIT = env.int("AI_DAILY_LIMIT", default=200)
