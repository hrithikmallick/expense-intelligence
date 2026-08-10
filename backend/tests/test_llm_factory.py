import pytest

from app.llm.factory import agno_model_settings, llm_config


def test_default_llm_is_local_ollama(monkeypatch):
    monkeypatch.delenv("AGENT_DEFAULT_PROVIDER", raising=False)
    monkeypatch.delenv("AGENT_DEFAULT_MODEL", raising=False)
    monkeypatch.delenv("AGENT_ROUTER_PROVIDER", raising=False)
    monkeypatch.delenv("AGENT_ROUTER_MODEL", raising=False)
    config = llm_config("router")
    assert config.provider == "ollama"
    assert config.model == "qwen3:4b"
    assert config.base_url == "http://127.0.0.1:11434"


def test_agent_specific_openai_config(monkeypatch):
    monkeypatch.setenv("AGENT_ROUTER_PROVIDER", "openai")
    monkeypatch.setenv("AGENT_ROUTER_MODEL", "gpt-4.1-mini")
    assert agno_model_settings("router") == {"provider": "openai", "model": "gpt-4.1-mini"}


def test_agent_specific_ollama_config(monkeypatch):
    monkeypatch.setenv("AGENT_TRANSACTION_PROVIDER", "ollama")
    monkeypatch.setenv("AGENT_TRANSACTION_MODEL", "qwen3:8b")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434")
    assert agno_model_settings("transaction") == {
        "provider": "ollama",
        "model": "qwen3:8b",
        "base_url": "http://localhost:11434",
    }


def test_agno_model_construction(monkeypatch):
    from app.llm.factory import agno_model

    monkeypatch.setenv("AGENT_ROUTER_PROVIDER", "ollama")
    monkeypatch.delenv("AGENT_ROUTER_MODEL", raising=False)
    monkeypatch.delenv("AGENT_DEFAULT_MODEL", raising=False)
    model = agno_model("router")
    assert model.id == "qwen3:4b"


def test_unsupported_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("AGENT_ROUTER_PROVIDER", "unknown")
    with pytest.raises(ValueError, match="Unsupported LLM provider"):
        llm_config("router")
