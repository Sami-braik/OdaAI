import pytest
from django.conf import settings

from config.settings.guards import assert_integration_credentials


@pytest.fixture(scope="session")
def django_db_modify_db_settings(django_db_modify_db_settings_parallel_suffix: None) -> None:
    """Runs before pytest-django provisions the test database.

    Only tests that request database access reach this fixture, so unit tests
    stay independent of credentials. Integration tests error out here, before
    any CREATE DATABASE, unless an isolated test login is configured.
    """
    assert_integration_credentials(settings.DATABASES)
