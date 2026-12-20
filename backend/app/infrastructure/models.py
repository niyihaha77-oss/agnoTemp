from agno.models.azure import AzureOpenAI
from agno.models.base import Model

from ..core.config import Settings
from .local import LocalBriefModel, LocalModel


def build_model(settings: Settings, local_type: type[LocalModel] = LocalBriefModel) -> Model:
    if settings.model_provider == "local":
        return local_type()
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
