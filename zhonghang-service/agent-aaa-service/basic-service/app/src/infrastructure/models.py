from agno.models.azure import AzureOpenAI
from agno.models.base import Model

from ..config import Settings
from .local import LocalBriefModel


def build_model(settings: Settings) -> Model:
    if settings.model_provider == "local":
        return LocalBriefModel()
    return AzureOpenAI(
        id=settings.azure_deployment,
        azure_deployment=settings.azure_deployment,
        azure_endpoint=str(settings.azure_endpoint),
        api_version=settings.azure_api_version,
        api_key=settings.azure_api_key.get_secret_value(),
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        client_params={
            "timeout": settings.model_timeout_seconds,
            "max_retries": settings.model_max_retries,
        },
    )
