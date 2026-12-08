"""Tests for app.config: settings come only from environment variables, and bad ones stop startup."""

import pytest

from app.config import ConfigError, Settings

URL = "postgresql://saathi:secret@localhost:5432/saathi"


def test_reads_required_and_default_values():
    settings = Settings.from_env({"DATABASE_URL": URL})

    assert settings.database_url == URL
    assert settings.log_level == "INFO"
    assert settings.db_pool_max == 4


def test_optional_values_can_be_overridden():
    settings = Settings.from_env({"DATABASE_URL": URL, "LOG_LEVEL": "debug", "DB_POOL_MAX": "8"})

    assert settings.log_level == "DEBUG"
    assert settings.db_pool_max == 8


@pytest.mark.parametrize("env", [{}, {"DATABASE_URL": "   "}])
def test_missing_database_url_stops_startup(env):
    with pytest.raises(ConfigError, match="DATABASE_URL is required"):
        Settings.from_env(env)


def test_every_problem_is_reported_at_once():
    with pytest.raises(ConfigError) as e:
        Settings.from_env({"LOG_LEVEL": "LOUD", "DB_POOL_MAX": "lots"})

    message = str(e.value)
    assert "DATABASE_URL" in message
    assert "LOG_LEVEL" in message
    assert "DB_POOL_MAX" in message


@pytest.mark.parametrize("value", ["0", "21", "-1"])
def test_pool_size_out_of_range_is_an_error(value):
    with pytest.raises(ConfigError, match="DB_POOL_MAX"):
        Settings.from_env({"DATABASE_URL": URL, "DB_POOL_MAX": value})


def test_repr_hides_the_password():
    assert "secret" not in repr(Settings.from_env({"DATABASE_URL": URL}))
