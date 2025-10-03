import pytest

from lacopro.config.settings import get_settings


def test_settings_load_env_values():
    settings = get_settings()
    assert settings.yunwu_api_base == "https://yunwu.ai"
    assert settings.binance_api_key
    assert "gpt-4o" in settings.yunwu_models
