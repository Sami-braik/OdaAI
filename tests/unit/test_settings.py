from pathlib import Path

import environ
import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from config.settings.guards import (
    apply_test_credentials,
    assert_integration_credentials,
    assert_production_safe,
    build_database_settings,
    isolate_test_databases,
    read_test_credentials,
    require,
)

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[2]

VALID = {
    "DB_HOST": r"localhost\SQLMAIN",
    "DB_PORT": "",
    "DB_NAME": "OdaDev",
    "DB_TEST_NAME": "test_OdaDev",
    "DB_USER": "",
    "DB_PASSWORD": "",
    "DB_DRIVER": "ODBC Driver 18 for SQL Server",
}


def make_env(**overrides: str) -> environ.Env:
    env = environ.Env()
    env.ENVIRON = {**VALID, **overrides}
    return env


def without(name: str) -> environ.Env:
    env = environ.Env()
    env.ENVIRON = {k: v for k, v in VALID.items() if k != name}
    return env


def test_named_instance_without_port_builds_sql_server_config() -> None:
    db = build_database_settings(make_env())["default"]

    assert db["ENGINE"] == "mssql"
    assert db["HOST"] == r"localhost\SQLMAIN"
    assert db["PORT"] == ""
    assert db["NAME"] == "OdaDev"
    assert db["TEST"] == {"NAME": "test_OdaDev"}
    assert db["OPTIONS"]["driver"] == "ODBC Driver 18 for SQL Server"
    assert db["OPTIONS"]["extra_params"] == "Encrypt=yes;TrustServerCertificate=no"


def test_explicit_port_and_sql_login_are_passed_through() -> None:
    db = build_database_settings(
        make_env(DB_HOST="localhost", DB_PORT="14330", DB_USER="oda_app", DB_PASSWORD="x")
    )["default"]

    assert (db["HOST"], db["PORT"], db["USER"], db["PASSWORD"]) == (
        "localhost",
        "14330",
        "oda_app",
        "x",
    )


def test_trust_server_certificate_is_opt_in() -> None:
    db = build_database_settings(make_env(DB_TRUST_SERVER_CERTIFICATE="True"))["default"]

    assert db["OPTIONS"]["extra_params"] == "Encrypt=yes;TrustServerCertificate=yes"


@pytest.mark.parametrize("name", ["DB_HOST", "DB_NAME", "DB_TEST_NAME", "DB_DRIVER"])
def test_missing_required_database_value_fails_fast(name: str) -> None:
    with pytest.raises(ImproperlyConfigured, match=name):
        build_database_settings(without(name))


def test_blank_required_value_is_treated_as_missing() -> None:
    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
        require(make_env(DJANGO_SECRET_KEY="   "), "DJANGO_SECRET_KEY")


@pytest.mark.parametrize("test_name", ["OdaDev", "odadev"])
def test_test_database_must_differ_from_main_database(test_name: str) -> None:
    with pytest.raises(ImproperlyConfigured, match="DB_TEST_NAME"):
        build_database_settings(make_env(DB_TEST_NAME=test_name))


@pytest.mark.parametrize("test_name", ["test_OdaDev", "TEST_odadev", "  test_OdaDev  "])
def test_test_database_named_test_prefix_plus_main_name_is_accepted(test_name: str) -> None:
    db = build_database_settings(make_env(DB_TEST_NAME=test_name))["default"]

    assert db["TEST"]["NAME"] == test_name.strip()


@pytest.mark.parametrize(
    "test_name",
    [
        "Production",  # unrelated, possibly real database
        "OdaProd",
        "test_OdaProd",  # test_ prefix but for another database
        "OdaDev_test",  # wrong convention
        "testOdaDev",  # missing separator
        "test_",
        "test_OdaDev_old",
    ],
)
def test_unrelated_test_database_name_is_rejected(test_name: str) -> None:
    with pytest.raises(ImproperlyConfigured, match="test_OdaDev"):
        build_database_settings(make_env(DB_TEST_NAME=test_name))


@pytest.mark.parametrize("value", ["", "   ", "\t"])
@pytest.mark.parametrize("name", ["DB_NAME", "DB_TEST_NAME"])
def test_blank_database_names_are_rejected(name: str, value: str) -> None:
    with pytest.raises(ImproperlyConfigured, match=name):
        build_database_settings(make_env(**{name: value}))


def test_named_instance_with_test_database_is_accepted() -> None:
    db = build_database_settings(
        make_env(DB_HOST=r"localhost\SQLMAIN", DB_NAME="Oda", DB_TEST_NAME="test_Oda")
    )["default"]

    assert (db["HOST"], db["PORT"], db["TEST"]["NAME"]) == (r"localhost\SQLMAIN", "", "test_Oda")


def test_isolated_test_settings_never_point_at_the_main_database() -> None:
    databases = isolate_test_databases(build_database_settings(make_env()))

    assert databases["default"]["NAME"] == "test_OdaDev"
    assert databases["default"]["TEST"]["NAME"] == "test_OdaDev"


def test_isolation_rejects_alias_without_test_prefixed_name() -> None:
    unsafe = {"default": {"ENGINE": "mssql", "NAME": "OdaDev", "TEST": {"NAME": "OdaDev"}}}

    with pytest.raises(ImproperlyConfigured, match="test_"):
        isolate_test_databases(unsafe)


def test_valid_isolated_test_credentials_replace_development_login() -> None:
    env = make_env(
        DB_USER="oda_dev",
        DB_PASSWORD="dev-pw",
        DB_TEST_USER="oda_test",
        DB_TEST_PASSWORD="test-pw",
    )
    creds = read_test_credentials(env)
    databases = apply_test_credentials(build_database_settings(env), creds)

    assert creds == ("oda_test", "test-pw")
    assert (databases["default"]["USER"], databases["default"]["PASSWORD"]) == (
        "oda_test",
        "test-pw",
    )
    assert_integration_credentials(databases)  # does not raise


def test_test_credentials_allowed_with_windows_auth_for_development() -> None:
    env = make_env(DB_TEST_USER="oda_test", DB_TEST_PASSWORD="test-pw")

    assert read_test_credentials(env) == ("oda_test", "test-pw")


def test_missing_test_credentials_never_fall_back_to_development_login() -> None:
    env = make_env(DB_USER="oda_dev", DB_PASSWORD="dev-pw")
    databases = apply_test_credentials(build_database_settings(env), read_test_credentials(env))

    assert read_test_credentials(env) is None
    assert (databases["default"]["USER"], databases["default"]["PASSWORD"]) == ("", "")
    with pytest.raises(ImproperlyConfigured, match="DB_TEST_USER"):
        assert_integration_credentials(databases)


@pytest.mark.parametrize(
    ("user", "password"),
    [("oda_test", ""), ("", "test-pw"), ("   ", "test-pw")],
)
def test_partial_test_credentials_are_rejected(user: str, password: str) -> None:
    with pytest.raises(ImproperlyConfigured, match="DB_TEST_USER and DB_TEST_PASSWORD"):
        read_test_credentials(make_env(DB_TEST_USER=user, DB_TEST_PASSWORD=password))


@pytest.mark.parametrize("test_user", ["oda_dev", "ODA_DEV", " oda_dev "])
def test_reusing_development_sql_login_for_tests_is_rejected(test_user: str) -> None:
    env = make_env(
        DB_USER="oda_dev",
        DB_PASSWORD="dev-pw",
        DB_TEST_USER=test_user,
        DB_TEST_PASSWORD="test-pw",
    )

    with pytest.raises(ImproperlyConfigured, match="DB_TEST_USER must differ from DB_USER"):
        read_test_credentials(env)


def test_development_settings_ignore_test_credentials() -> None:
    db = build_database_settings(
        make_env(
            DB_USER="oda_dev",
            DB_PASSWORD="dev-pw",
            DB_TEST_USER="oda_test",
            DB_TEST_PASSWORD="test-pw",
        )
    )["default"]

    assert (db["USER"], db["PASSWORD"], db["NAME"]) == ("oda_dev", "dev-pw", "OdaDev")


@pytest.mark.parametrize("credentials", [None, ("oda_test", "test-pw")])
def test_test_settings_never_use_windows_integrated_auth(credentials) -> None:
    databases = apply_test_credentials(build_database_settings(make_env()), credentials)

    assert databases["default"]["Trusted_Connection"] == "no"


def test_disabled_trusted_connection_reaches_the_odbc_connection_string() -> None:
    # mssql-django builds the ODBC string from the settings dict; with no USER it
    # would otherwise add Trusted_Connection=yes (the developer's Windows login).
    from mssql.base import DatabaseWrapper

    config = apply_test_credentials(build_database_settings(make_env()), None)["default"]
    wrapper = DatabaseWrapper(config, alias="unit-check")
    connstr = wrapper._build_connection_string(config, config["OPTIONS"]["driver"])

    assert "Trusted_Connection=no" in connstr
    assert "Trusted_Connection=yes" not in connstr
    assert "UID=" not in connstr


def test_development_windows_auth_is_preserved() -> None:
    db = build_database_settings(make_env())["default"]

    assert (db["USER"], db["PASSWORD"]) == ("", "")
    assert "Trusted_Connection" not in db  # development keeps integrated auth


def test_loaded_test_settings_never_carry_development_credentials() -> None:
    # Unit tests run with or without DB_TEST_* configured; either way the
    # development login is absent and no connection is opened.
    expected = read_test_credentials(environ.Env()) or ("", "")
    for config in settings.DATABASES.values():
        assert (config["USER"], config["PASSWORD"]) == expected


def test_credential_guard_runs_before_test_database_provisioning() -> None:
    # tests/conftest.py overrides django_db_modify_db_settings with the guard.
    # pytest-django's django_db_setup requests that fixture before calling
    # setup_databases(), so a missing test login stops provisioning.
    import inspect

    from pytest_django import fixtures

    from tests import conftest

    setup_params = inspect.signature(fixtures.django_db_setup).parameters
    assert "django_db_modify_db_settings" in setup_params
    assert "assert_integration_credentials" in inspect.getsource(
        conftest.django_db_modify_db_settings
    )


def test_loaded_test_settings_use_only_the_disposable_database() -> None:
    for config in settings.DATABASES.values():
        assert config["NAME"] == config["TEST"]["NAME"]
        assert config["NAME"].casefold().startswith("test_")


@pytest.mark.parametrize("port", ["abc", "0", "70000", "-1"])
def test_invalid_port_is_rejected(port: str) -> None:
    with pytest.raises(ImproperlyConfigured, match="DB_PORT"):
        build_database_settings(make_env(DB_PORT=port))


@pytest.mark.parametrize(
    ("user", "password"),
    [("oda_app", ""), ("", "secret")],
)
def test_partial_sql_login_is_rejected(user: str, password: str) -> None:
    with pytest.raises(ImproperlyConfigured):
        build_database_settings(make_env(DB_USER=user, DB_PASSWORD=password))


def test_production_accepts_safe_values() -> None:
    databases = build_database_settings(make_env())

    assert_production_safe(debug=False, allowed_hosts=["api.example.test"], databases=databases)


@pytest.mark.parametrize(
    ("debug", "hosts", "trust"),
    [
        (True, ["api.example.test"], "False"),
        (False, [], "False"),
        (False, ["*"], "False"),
        (False, ["api.example.test"], "True"),
    ],
)
def test_production_rejects_unsafe_values(debug: bool, hosts: list[str], trust: str) -> None:
    databases = build_database_settings(make_env(DB_TRUST_SERVER_CERTIFICATE=trust))

    with pytest.raises(ImproperlyConfigured):
        assert_production_safe(debug=debug, allowed_hosts=hosts, databases=databases)


def test_loaded_settings_use_sql_server_only_and_never_append_slash() -> None:
    assert {db["ENGINE"] for db in settings.DATABASES.values()} == {"mssql"}
    assert settings.APPEND_SLASH is False


def test_env_example_parses_into_a_valid_named_instance_config() -> None:
    class ExampleEnv(environ.Env):
        ENVIRON: dict[str, str] = {}

    ExampleEnv.read_env(REPO_ROOT / ".env.example")
    env = ExampleEnv()

    db = build_database_settings(env)["default"]

    assert db["HOST"] == r"localhost\SQLMAIN"
    assert db["PORT"] == ""
    assert env.str("DJANGO_SECRET_KEY") == ""
    assert env.str("DB_PASSWORD") == ""
    assert env.str("DB_TEST_PASSWORD") == ""
    assert read_test_credentials(env) is None
    # The example ships with AI off and no key.
    assert env.str("GEMINI_API_KEY") == ""
    assert env.bool("AI_ENABLED") is False
