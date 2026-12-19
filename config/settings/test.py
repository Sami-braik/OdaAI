"""Test settings.

Integration tests need a dedicated, disposable SQL Server database named
test_<DB_NAME>, ideally reached with a login that has no rights on any real
database. Values from the process environment or .env always win. When they are absent,
synthetic placeholders let unit tests import settings without credentials. The
placeholder host uses the reserved ``.invalid`` domain, so any accidental
database access fails loudly instead of reaching a real server. The engine is
still SQL Server: there is no SQLite fallback.
"""

import os
from pathlib import Path

import environ

_ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"
if _ENV_FILE.is_file():
    environ.Env.read_env(_ENV_FILE)

for _name, _placeholder in {
    "DJANGO_SECRET_KEY": "unit-tests-only-not-a-secret",
    "DB_HOST": "sqlserver-not-configured.invalid",
    "DB_NAME": "OdaUnitPlaceholder",
    "DB_TEST_NAME": "test_OdaUnitPlaceholder",
    "DB_DRIVER": "ODBC Driver 18 for SQL Server",
}.items():
    os.environ.setdefault(_name, _placeholder)

from config.settings.base import *  # noqa: E402, F403
from config.settings.base import DATABASES, env  # noqa: E402
from config.settings.guards import (  # noqa: E402
    apply_test_credentials,
    isolate_test_databases,
    read_test_credentials,
)

# DB_TEST_NAME was validated as test_<DB_NAME> while building DATABASES. Here
# every alias is pointed at that disposable database so nothing in a test run,
# including management commands, can reach DB_NAME.
DATABASES = isolate_test_databases(DATABASES)

# Development credentials (DB_USER/DB_PASSWORD) are never used under test
# settings. Real SQL Server tests require DB_TEST_USER/DB_TEST_PASSWORD; the
# check runs in tests/conftest.py before any test database is provisioned.
DATABASES = apply_test_credentials(DATABASES, read_test_credentials(env))

DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Automated tests never reach a real AI provider, whatever .env contains.
AI_ENABLED = False
AI_PROVIDER = ""
AI_MODEL = ""
GEMINI_API_KEY = ""
