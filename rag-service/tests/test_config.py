"""Tests for app.config: settings come only from environment variables, and bad ones stop startup."""

import pytest

from app.config import GEMINI_OPENAI_BASE_URL, ConfigError, EmbeddingSettings, Settings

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


def test_embedding_defaults_point_at_gemini():
    settings = EmbeddingSettings.from_env({"EMBEDDING_API_KEY": "k"})

    assert settings.base_url == GEMINI_OPENAI_BASE_URL
    assert settings.model == "gemini-embedding-2"
    assert settings.dim == 768  # must match vector(768) in V1__init.sql


def test_embedding_key_required_except_for_dry_run():
    with pytest.raises(ConfigError, match="EMBEDDING_API_KEY is required"):
        EmbeddingSettings.from_env({})

    assert EmbeddingSettings.from_env({}, require_key=False).api_key == ""


def test_embedding_bad_values_are_all_reported():
    env = {"EMBEDDING_API_KEY": "k", "EMBEDDING_DIM": "abc", "EMBEDDING_MAX_RETRIES": "9",
           "EMBEDDING_BASE_URL": "http://insecure", "EMBEDDING_DOC_TEMPLATE": "no placeholder"}

    with pytest.raises(ConfigError) as err:
        EmbeddingSettings.from_env(env)

    for name in ("EMBEDDING_DIM", "EMBEDDING_MAX_RETRIES", "EMBEDDING_BASE_URL", "EMBEDDING_DOC_TEMPLATE"):
        assert name in str(err.value)


def test_embedding_repr_hides_the_key():
    assert "secret-key" not in repr(EmbeddingSettings.from_env({"EMBEDDING_API_KEY": "secret-key"}))


def test_retrieval_defaults_and_overrides():
    from app.config import RetrievalSettings

    assert RetrievalSettings.from_env({}) == RetrievalSettings(min_score=0.69, alias_boost=0.15, chunks_per_scheme=3)
    assert RetrievalSettings.from_env({"RETRIEVAL_MIN_SCORE": "0.62"}).min_score == 0.62
    with pytest.raises(ConfigError, match="RETRIEVAL_MIN_SCORE"):
        RetrievalSettings.from_env({"RETRIEVAL_MIN_SCORE": "high"})


def test_query_template_needs_text_placeholder():
    with pytest.raises(ConfigError, match="EMBEDDING_QUERY_TEMPLATE"):
        EmbeddingSettings.from_env({"EMBEDDING_API_KEY": "k", "EMBEDDING_QUERY_TEMPLATE": "no placeholder"})


def test_llm_settings_reuse_the_embedding_key_and_default_to_flash_lite():
    from app.config import LlmSettings

    settings = LlmSettings.from_env({"EMBEDDING_API_KEY": "shared-key"})

    assert settings.api_key == "shared-key"
    assert settings.model == "gemini-3.5-flash-lite"
    assert (settings.timeout_s, settings.max_retries, settings.reasoning_effort) == (15.0, 1, None)
    assert settings.ask_deadline_s == 30.0
    assert "shared-key" not in repr(settings)
    assert LlmSettings.from_env({"EMBEDDING_API_KEY": "a", "LLM_API_KEY": "b"}).api_key == "b"


def test_llm_settings_errors():
    from app.config import LlmSettings

    with pytest.raises(ConfigError) as err:
        LlmSettings.from_env({"LLM_REASONING_EFFORT": "max", "LLM_TIMEOUT_S": "0"})

    for name in ("LLM_API_KEY", "LLM_REASONING_EFFORT", "LLM_TIMEOUT_S"):
        assert name in str(err.value)
