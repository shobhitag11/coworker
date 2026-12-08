"""Model gateway: one interface to approved model providers."""

from coworker_core.settings import Settings

from .gateway import ModelGateway
from .providers import AzureOpenAIProvider, OpenAIProvider, ScriptedProvider, UnconfiguredProvider
from .providers.recorded import demo_scenario, make_demo_provider
from .types import (
    ChatMessage,
    ChatTurn,
    GatewayResult,
    ModelConfigurationError,
    ModelGatewayError,
    ModelOutputError,
    ModelProvider,
    ModelRequest,
    ProviderResponse,
    ToolCall,
    ToolSpec,
    TransientModelError,
)


def build_gateway(settings: Settings) -> ModelGateway:
    """Construct the gateway for the configured provider.

    A missing credential does not stop the platform from starting; the
    provider then fails every call with a clear configuration error.
    """
    provider: ModelProvider
    if settings.model_provider == "openai":
        if settings.openai_api_key is None:
            provider = UnconfiguredProvider("openai", "set COWORKER_OPENAI_API_KEY in .env and restart")
        else:
            provider = OpenAIProvider(api_key=settings.openai_api_key.get_secret_value(),
                                      model=settings.openai_model, base_url=settings.openai_base_url,
                                      timeout_seconds=settings.model_timeout_seconds)
    else:
        missing = [n for n in ("azure_openai_endpoint", "azure_openai_deployment", "azure_openai_api_key")
                   if not getattr(settings, n)]
        if missing:
            hint = "set " + ", ".join(f"COWORKER_{m.upper()}" for m in missing)
            provider = UnconfiguredProvider("azure_openai", hint)
        else:
            provider = AzureOpenAIProvider(
                endpoint=settings.azure_openai_endpoint, deployment=settings.azure_openai_deployment,
                api_key=settings.azure_openai_api_key.get_secret_value(),
                api_version=settings.azure_openai_api_version, timeout_seconds=settings.model_timeout_seconds,
            )
    provider = make_demo_provider(provider, settings.demo_library_dir, settings.demo_pace)
    return ModelGateway(provider, schema_repair_attempts=settings.model_schema_repair_attempts)


def provider_status(settings: Settings) -> dict[str, object]:
    configured = (settings.openai_api_key is not None if settings.model_provider == "openai"
                  else all(getattr(settings, n) for n in ("azure_openai_endpoint", "azure_openai_deployment",
                                                         "azure_openai_api_key")))
    model = settings.openai_model if settings.model_provider == "openai" else settings.azure_openai_deployment
    return {"provider": settings.model_provider, "model": model, "configured": configured}


__all__ = [
    "AzureOpenAIProvider",
    "ChatMessage",
    "ChatTurn",
    "GatewayResult",
    "ModelConfigurationError",
    "ModelGateway",
    "ModelGatewayError",
    "ModelOutputError",
    "ModelProvider",
    "ModelRequest",
    "OpenAIProvider",
    "ProviderResponse",
    "ScriptedProvider",
    "ToolCall",
    "ToolSpec",
    "TransientModelError",
    "UnconfiguredProvider",
    "build_gateway",
    "demo_scenario",
    "make_demo_provider",
    "provider_status",
]
