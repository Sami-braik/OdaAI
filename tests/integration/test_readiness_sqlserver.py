"""Needs a real, disposable SQL Server test database configured in .env.

Run with: .venv\\Scripts\\python.exe -m pytest -m sqlserver
pytest-django creates DB_TEST_NAME (test_<DB_NAME>) and applies migrations to
it, connecting with the isolated DB_TEST_USER/DB_TEST_PASSWORD login, which
needs permission to create and drop that database only. Without that login the
run stops before provisioning (tests/conftest.py). Never point it at real data.
"""

import pytest
from django.conf import settings
from django.db import connection
from rest_framework.test import APIClient

from apps.common.health import database_is_ready

pytestmark = [pytest.mark.sqlserver, pytest.mark.django_db]


def test_connected_to_the_disposable_sql_server_test_database() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT DB_NAME(), CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(64))")
        db_name, version = cursor.fetchone()

    assert db_name == settings.DATABASES["default"]["NAME"]
    assert db_name.casefold().startswith("test")
    assert version


def test_readiness_reports_ready_against_sql_server() -> None:
    assert database_is_ready() is True

    response = APIClient().get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
