"""Dependency probes used by the readiness endpoint."""

from __future__ import annotations

import logging

from django.db import DatabaseError, connections

logger = logging.getLogger(__name__)

# Upper bound for the probe query itself. Login time is bounded separately by
# OPTIONS["connection_timeout"]. Applied only around the probe, so migrations
# and other legitimate long operations keep the connection's own setting.
PROBE_QUERY_TIMEOUT_SECONDS = 2


def database_is_ready(
    alias: str = "default", timeout_seconds: int = PROBE_QUERY_TIMEOUT_SECONDS
) -> bool:
    """Run ``SELECT 1`` on the configured SQL Server. Never raises."""
    connection = connections[alias]
    try:
        # Convert raw pyodbc errors (including on the timeout attribute) into
        # Django's DatabaseError hierarchy.
        with connection.wrap_database_errors:
            connection.ensure_connection()
            raw = connection.connection
            # pyodbc Connection.timeout: per-statement limit in seconds, 0 = none.
            previous_timeout = raw.timeout
            raw.timeout = timeout_seconds
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    row = cursor.fetchone()
            finally:
                raw.timeout = previous_timeout
    except DatabaseError as exc:
        # Log the error class only: driver messages can echo connection details.
        logger.warning("Readiness database probe failed: %s", type(exc).__name__)
        return False
    return row is not None and row[0] == 1
