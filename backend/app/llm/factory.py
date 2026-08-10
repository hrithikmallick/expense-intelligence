from dataclasses import dataclass
from os import getenv


@dataclass(frozen=True)
class LLMConfig:
    agent: str
    provider: str
    model: str
    base_url: str | None = None


DEFAULT_MODELS = {"openai": "gpt-4.1-mini", "ollama": "qwen3:4b"}


def env_value(name: str, default: str | None = None) -> str | None:
    value = getenv(name)
    return value if value else default


def llm_config(agent: str) -> LLMConfig:
    """Resolves provider/model per agent without constructing network clients."""
    key = agent.upper()
    provider = env_value(
        f"AGENT_{key}_PROVIDER",
        env_value("AGENT_DEFAULT_PROVIDER", "ollama"),
    ).lower()
    if provider not in DEFAULT_MODELS:
        raise ValueError(f"Unsupported LLM provider: {provider}")
    model = env_value(
        f"AGENT_{key}_MODEL",
        env_value("AGENT_DEFAULT_MODEL", DEFAULT_MODELS[provider]),
    )
    base_url = getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434") if provider == "ollama" else None
    return LLMConfig(agent=agent, provider=provider, model=model, base_url=base_url)


def agno_model_settings(agent: str) -> dict:
    """Returns minimal settings the future Agno layer can use to build its model."""
    config = llm_config(agent)
    settings = {"provider": config.provider, "model": config.model}
    if config.base_url:
        settings["base_url"] = config.base_url
    return settings


def agno_model(agent: str):
    """Builds an Agno model from resolved config; network calls happen only on run."""
    config = llm_config(agent)
    if config.provider == "openai":
        from agno.models.openai import OpenAIChat

        return OpenAIChat(id=config.model)

    from agno.models.ollama import Ollama

    return Ollama(id=config.model, host=config.base_url)
