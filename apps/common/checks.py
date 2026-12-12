"""System checks run by ``manage.py check``. They do not open a DB connection."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from django.conf import settings
from django.core.checks import CheckMessage, Error, register

from config.settings.guards import SQL_SERVER_ENGINE

CHECK_TAG = "sqlserver"


def installed_odbc_drivers() -> list[str]:
    import pyodbc

    return list(pyodbc.drivers())


def find_database_problems(
    databases: dict[str, dict[str, Any]],
    list_drivers: Callable[[], Iterable[str]] = installed_odbc_drivers,
) -> list[CheckMessage]:
    """Report non-SQL Server engines and ODBC drivers missing on this machine."""
    problems: list[CheckMessage] = []
    drivers: set[str] | None = None
    for alias, config in databases.items():
        if config.get("ENGINE") != SQL_SERVER_ENGINE:
            problems.append(
                Error(
                    f"Database '{alias}' must use the SQL Server engine '{SQL_SERVER_ENGINE}'.",
                    id="common.E001",
                )
            )
            continue
        driver = config.get("OPTIONS", {}).get("driver", "")
        if drivers is None:
            try:
                drivers = set(list_drivers())
            except ImportError:
                problems.append(
                    Error(
                        "pyodbc cannot be imported.",
                        hint="Install the unixODBC/ODBC runtime and the locked requirements.",
                        id="common.E002",
                    )
                )
                return problems
        if driver not in drivers:
            problems.append(
                Error(
                    f"ODBC driver '{driver}' for database '{alias}' is not installed.",
                    hint="Install Microsoft ODBC Driver 18 for SQL Server or fix DB_DRIVER. "
                    f"Installed drivers: {sorted(drivers) or 'none'}.",
                    id="common.E003",
                )
            )
    return problems


@register(CHECK_TAG)
def check_sql_server_driver(app_configs: Any = None, **kwargs: Any) -> list[CheckMessage]:
    return find_database_problems(settings.DATABASES)
