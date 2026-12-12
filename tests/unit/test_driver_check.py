import pytest

from apps.common.checks import find_database_problems

pytestmark = pytest.mark.unit

DRIVER = "ODBC Driver 18 for SQL Server"


def sql_server(driver: str = DRIVER) -> dict:
    return {"default": {"ENGINE": "mssql", "OPTIONS": {"driver": driver}}}


def test_installed_driver_passes() -> None:
    assert find_database_problems(sql_server(), lambda: [DRIVER, "SQL Server"]) == []


def test_missing_driver_is_reported_with_installed_list() -> None:
    problems = find_database_problems(sql_server(), lambda: ["ODBC Driver 17 for SQL Server"])

    assert [p.id for p in problems] == ["common.E003"]
    assert DRIVER in problems[0].msg
    assert "ODBC Driver 17 for SQL Server" in problems[0].hint


def test_non_sql_server_engine_is_an_error() -> None:
    databases = {"default": {"ENGINE": "django.db.backends.sqlite3"}}

    problems = find_database_problems(databases, lambda: [DRIVER])

    assert [p.id for p in problems] == ["common.E001"]


def test_unimportable_pyodbc_is_reported() -> None:
    def broken() -> list[str]:
        raise ImportError("libodbc.so.2: cannot open shared object file")

    problems = find_database_problems(sql_server(), broken)

    assert [p.id for p in problems] == ["common.E002"]
