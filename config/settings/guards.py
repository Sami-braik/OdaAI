"""Pure helpers that turn environment values into validated settings.

Kept free of module-level side effects so unit tests can exercise them with a
synthetic environment and without a database.
"""

from __future__ import annotations

from typing import Any

import environ
from django.core.exceptions import ImproperlyConfigured

SQL_SERVER_ENGINE = "mssql"
TEST_DATABASE_PREFIX = "test_"


def expected_test_database_name(name: str) -> str:
    """The only accepted disposable test database name for ``name``."""
    return f"{TEST_DATABASE_PREFIX}{name}"


def require(env: environ.Env, name: str) -> str:
    """Return a non-blank environment value or fail fast."""
    value = env.str(name, default="").strip()
    if not value:
        raise ImproperlyConfigured(f"Missing required environment variable: {name}")
    return value


def build_database_settings(env: environ.Env) -> dict[str, dict[str, Any]]:
    """Build the SQL Server DATABASES setting. There is no other engine.

    DB_HOST accepts a named instance such as ``localhost\\SQLMAIN``; leave
    DB_PORT empty in that case. An empty DB_USER selects Windows integrated
    authentication (mssql-django adds ``Trusted_Connection=yes``).
    """
    host = require(env, "DB_HOST")
    name = require(env, "DB_NAME")
    test_name = require(env, "DB_TEST_NAME")
    driver = require(env, "DB_DRIVER")

    if name.casefold() == test_name.casefold():
        raise ImproperlyConfigured("DB_TEST_NAME must differ from DB_NAME.")
    expected_test_name = expected_test_database_name(name)
    if test_name.casefold() != expected_test_name.casefold():
        # Test runs create and drop this database, so it must be a dedicated
        # disposable one, never an unrelated (possibly real) database.
        raise ImproperlyConfigured(
            f"DB_TEST_NAME must be '{expected_test_name}' (test_ + DB_NAME), got '{test_name}'."
        )

    port = env.str("DB_PORT", default="").strip()
    if port and not (port.isdigit() and 0 < int(port) < 65536):
        raise ImproperlyConfigured("DB_PORT must be empty or a TCP port number.")

    user = env.str("DB_USER", default="").strip()
    password = env.str("DB_PASSWORD", default="")
    if password and not user:
        raise ImproperlyConfigured("DB_PASSWORD is set but DB_USER is empty.")
    if user and not password:
        raise ImproperlyConfigured("DB_USER is set but DB_PASSWORD is empty.")

    trust_certificate = env.bool("DB_TRUST_SERVER_CERTIFICATE", default=False)

    return {
        "default": {
            "ENGINE": SQL_SERVER_ENGINE,
            "NAME": name,
            "USER": user,
            "PASSWORD": password,
            "HOST": host,
            "PORT": port,
            "OPTIONS": {
                "driver": driver,
                "extra_params": (
                    "Encrypt=yes;TrustServerCertificate=" + ("yes" if trust_certificate else "no")
                ),
                # Keep failures short so readiness probes answer quickly.
                "connection_timeout": 5,
                "connection_retries": 1,
                "connection_retry_backoff_time": 1,
            },
            "TEST": {"NAME": test_name},
        }
    }


def read_test_credentials(env: environ.Env) -> tuple[str, str] | None:
    """Return the isolated integration-test SQL login, or None if not configured.

    Both DB_TEST_USER and DB_TEST_PASSWORD, or neither. The test login must not
    be the development login (DB_USER), compared case-insensitively.
    """
    user = env.str("DB_TEST_USER", default="").strip()
    password = env.str("DB_TEST_PASSWORD", default="")
    if not user and not password.strip():
        return None
    if not user or not password:
        raise ImproperlyConfigured("Set both DB_TEST_USER and DB_TEST_PASSWORD, or neither.")
    dev_user = env.str("DB_USER", default="").strip()
    if dev_user and dev_user.casefold() == user.casefold():
        raise ImproperlyConfigured("DB_TEST_USER must differ from DB_USER.")
    return user, password


def apply_test_credentials(
    databases: dict[str, dict[str, Any]], credentials: tuple[str, str] | None
) -> dict[str, dict[str, Any]]:
    """Replace development credentials with the isolated test login.

    Development credentials are always dropped. Without test credentials USER
    and PASSWORD are left empty, and ``assert_integration_credentials`` refuses
    to provision a test database.

    ``Trusted_Connection: "no"`` stops mssql-django from treating an empty USER
    as Windows integrated auth, so management commands run with test settings
    can never connect as the developer's Windows identity.
    """
    user, password = credentials or ("", "")
    return {
        alias: {**config, "USER": user, "PASSWORD": password, "Trusted_Connection": "no"}
        for alias, config in databases.items()
    }


def assert_integration_credentials(databases: dict[str, dict[str, Any]]) -> None:
    """Refuse real SQL Server tests unless an explicit test login is configured.

    Called before test database provisioning. Empty USER would otherwise mean
    Windows integrated auth, which is the developer's own identity.
    """
    for alias, config in databases.items():
        if not config.get("USER") or not config.get("PASSWORD"):
            raise ImproperlyConfigured(
                f"Database '{alias}': SQL Server integration tests need DB_TEST_USER and "
                "DB_TEST_PASSWORD (an isolated test login). Development credentials are never used."
            )


def isolate_test_databases(
    databases: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Point every alias at its disposable test database, never the main one.

    Used by test settings so that commands run outside the test runner (for
    example ``manage.py migrate --settings=config.settings.test``) also reach
    only the ``test_`` database. The test runner itself uses TEST['NAME'].
    """
    isolated: dict[str, dict[str, Any]] = {}
    for alias, config in databases.items():
        test_name = (config.get("TEST") or {}).get("NAME") or ""
        if not test_name.casefold().startswith(TEST_DATABASE_PREFIX):
            raise ImproperlyConfigured(
                f"Database '{alias}' needs a TEST NAME starting with '{TEST_DATABASE_PREFIX}'."
            )
        isolated[alias] = {**config, "NAME": test_name, "TEST": {**config["TEST"]}}
    return isolated


def assert_production_safe(
    *, debug: bool, allowed_hosts: list[str], databases: dict[str, dict[str, Any]]
) -> None:
    """Refuse production settings that would weaken transport or host checks."""
    if debug:
        raise ImproperlyConfigured("DJANGO_DEBUG must be False in production.")
    if not allowed_hosts or "*" in allowed_hosts:
        raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must list explicit hosts in production.")
    for alias, config in databases.items():
        extra = config.get("OPTIONS", {}).get("extra_params", "")
        if "TrustServerCertificate=yes" in extra:
            raise ImproperlyConfigured(
                f"Database '{alias}' must verify the server certificate in production."
            )
