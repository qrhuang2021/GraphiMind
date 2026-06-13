from graphimind.settings import Settings


def test_settings_loads_local_env_file(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "JIEKOU_API_KEY=local-key",
                "JIEKOU_BASE_URL=https://example.test/openai/v1",
                "GRAPHIMIND_DATABASE_URL=sqlite:///./data/test.sqlite3",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.delenv("JIEKOU_API_KEY", raising=False)
    monkeypatch.delenv("JIEKOU_BASE_URL", raising=False)
    monkeypatch.delenv("GRAPHIMIND_DATABASE_URL", raising=False)

    settings = Settings.from_env(env_file)

    assert settings.jiekou_api_key == "local-key"
    assert settings.jiekou_base_url == "https://example.test/openai/v1"
    assert settings.database_url == "sqlite:///./data/test.sqlite3"


def test_settings_prefers_process_env_over_local_env_file(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("JIEKOU_API_KEY=local-key", encoding="utf-8")
    monkeypatch.setenv("JIEKOU_API_KEY", "process-key")

    settings = Settings.from_env(env_file)

    assert settings.jiekou_api_key == "process-key"


def test_settings_supports_local_jiekou_openai_url_aliases(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "JIEKOU_OPENAI_BASE_URL=https://example.test/openai",
                "JIEKOU_OPENAI_CHAT_URL=https://example.test/openai/v1/chat/completions",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.delenv("JIEKOU_BASE_URL", raising=False)
    monkeypatch.delenv("JIEKOU_OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("JIEKOU_OPENAI_CHAT_URL", raising=False)

    settings = Settings.from_env(env_file)

    assert settings.jiekou_base_url == "https://example.test/openai"
    assert settings.jiekou_chat_url == "https://example.test/openai/v1/chat/completions"


def test_settings_use_current_jiekou_chat_defaults(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    monkeypatch.delenv("JIEKOU_BASE_URL", raising=False)
    monkeypatch.delenv("JIEKOU_OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("JIEKOU_API_KEY", raising=False)

    settings = Settings.from_env(env_file)

    assert settings.jiekou_base_url == "https://api.highwayapi.ai/openai/v1"
    assert settings.default_generation_model == "gpt-5.5"


def test_settings_exposes_openai_generation_catalog_from_code(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    monkeypatch.delenv("JIEKOU_API_KEY", raising=False)
    monkeypatch.delenv("JIEKOU_BASE_URL", raising=False)

    settings = Settings.from_env(env_file)

    assert [model.id for model in settings.generation_model_catalog] == [
        "gpt-5.5",
        "gpt-5.5-pro",
        "gpt-5.4",
        "gpt-5.4-mini",
        "gpt-5.4-nano",
    ]
    assert settings.generation_model_catalog[0].is_default is True
