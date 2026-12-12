import contextlib

import pytest
from django.db import OperationalError
from django.urls import reverse
from rest_framework.test import APIClient

from apps.common import health
from apps.common.views import NOT_READY_MESSAGE, ReadinessAPIView

pytestmark = pytest.mark.unit


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def test_health_routes_are_slashless_under_api_v1() -> None:
    assert reverse("common:health-live") == "/api/v1/health/live"
    assert reverse("common:health-ready") == "/api/v1/health/ready"


def test_liveness_returns_ok_without_database_access(client: APIClient) -> None:
    # Database access is blocked in unit tests, so any query would raise here.
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_trailing_slash_is_not_redirected(client: APIClient) -> None:
    response = client.get("/api/v1/health/live/")

    assert response.status_code == 404


def test_liveness_rejects_other_methods(client: APIClient) -> None:
    assert client.post("/api/v1/health/live").status_code == 405


def test_readiness_ok_when_database_answers(client: APIClient, monkeypatch) -> None:
    monkeypatch.setattr(ReadinessAPIView, "checker", staticmethod(lambda: True))

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readiness_503_hides_internal_details(client: APIClient, monkeypatch) -> None:
    monkeypatch.setattr(ReadinessAPIView, "checker", staticmethod(lambda: False))

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "message": NOT_READY_MESSAGE}


class _RawConnection:
    """Stands in for a pyodbc connection: only the timeout attribute matters."""

    def __init__(self, timeout: int = 0) -> None:
        self.timeout = timeout


class _Cursor:
    def __init__(self, raw: _RawConnection, row=None, error: Exception | None = None) -> None:
        self.raw, self.row, self.error = raw, row, error
        self.executed: list[tuple[str, int]] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None

    def execute(self, sql: str) -> None:
        # Record the timeout in force while the statement runs.
        self.executed.append((sql, self.raw.timeout))
        if self.error:
            raise self.error

    def fetchone(self):
        return self.row


class _Connection:
    def __init__(self, row=None, query_error: Exception | None = None, connect_error=None) -> None:
        self.connection = _RawConnection(timeout=0)
        self._cursor = _Cursor(self.connection, row=row, error=query_error)
        self._connect_error = connect_error
        self.wrap_database_errors = contextlib.nullcontext()

    def ensure_connection(self) -> None:
        if self._connect_error:
            raise self._connect_error

    def cursor(self) -> _Cursor:
        return self._cursor


def use(monkeypatch, connection: _Connection) -> _Connection:
    monkeypatch.setattr(health, "connections", {"default": connection})
    return connection


def test_database_probe_runs_select_one_with_probe_timeout(monkeypatch) -> None:
    conn = use(monkeypatch, _Connection(row=(1,)))

    assert health.database_is_ready() is True
    assert conn._cursor.executed == [("SELECT 1", health.PROBE_QUERY_TIMEOUT_SECONDS)]


def test_probe_timeout_is_bounded_and_short() -> None:
    assert 0 < health.PROBE_QUERY_TIMEOUT_SECONDS <= 5


def test_database_probe_restores_previous_timeout(monkeypatch) -> None:
    conn = use(monkeypatch, _Connection(row=(1,)))
    conn.connection.timeout = 0  # connection default: unlimited, e.g. for migrations

    health.database_is_ready(timeout_seconds=3)

    assert conn._cursor.executed == [("SELECT 1", 3)]
    assert conn.connection.timeout == 0


def test_database_probe_restores_timeout_when_query_fails(monkeypatch) -> None:
    conn = use(monkeypatch, _Connection(query_error=OperationalError("Query timeout expired")))
    conn.connection.timeout = 7

    assert health.database_is_ready() is False
    assert conn.connection.timeout == 7


def test_real_wrapper_maps_raw_pyodbc_errors_to_django_errors() -> None:
    # The probe relies on this to catch driver errors raised while setting the
    # timeout attribute. No connection is opened.
    import pyodbc
    from django.db import DatabaseError, connections

    with pytest.raises(DatabaseError), connections["default"].wrap_database_errors:
        raise pyodbc.OperationalError("HYT00", "Query timeout expired")


def test_database_probe_returns_false_on_unexpected_row(monkeypatch) -> None:
    use(monkeypatch, _Connection(row=None))

    assert health.database_is_ready() is False


def test_database_probe_swallows_errors_and_logs_class_only(monkeypatch, caplog) -> None:
    error = OperationalError("Login failed for user 'secret_user' server=hidden-host")
    use(monkeypatch, _Connection(connect_error=error))

    assert health.database_is_ready() is False
    assert "OperationalError" in caplog.text
    assert "secret_user" not in caplog.text
    assert "hidden-host" not in caplog.text
