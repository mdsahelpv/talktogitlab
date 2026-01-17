from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from ..llm_providers import LLMProviderType, LLMConfig, LLMProviderFactory, llm_manager
from ..model_selector import model_selector, SecurityLevel
from ..config import settings

router = APIRouter()

class ModelConfigRequest(BaseModel):
    provider_type: str
    model_name: str
    temperature: Optional[float] = 0.1
    max_tokens: Optional[int] = 2048
    api_key: Optional[str] = None
    base_url: Optional[str] = None

class ModelSelectRequest(BaseModel):
    repo_id: Optional[str] = None
    preferred_provider: Optional[str] = None
    security_override: Optional[str] = None

class ModelResponse(BaseModel):
    provider_type: str
    model_name: str
    is_available: bool
    security_level: Optional[str] = None
    config_valid: bool = True

class ProviderStatus(BaseModel):
    provider_type: str
    is_available: bool
    models: List[str]
    requires_api_key: bool

@router.get("/providers", response_model=List[ProviderStatus])
async def get_available_providers():
    """Get status of all available LLM providers."""
    providers = []

    for provider_type in LLMProviderType:
        try:
            # Create a basic config for checking availability
            config = LLMConfig(
                provider_type=provider_type,
                model_name="test",
                api_key=getattr(settings, f"{provider_type.value}_api_key", None),
                base_url=getattr(settings, f"{provider_type.value}_base_url", settings.ollama_base_url)
            )

            provider = LLMProviderFactory.create_provider(config)
            is_available = await provider.check_availability()
            models = await provider.get_available_models()
            requires_api_key = provider_type != LLMProviderType.OLLAMA

            providers.append(ProviderStatus(
                provider_type=provider_type.value,
                is_available=is_available,
                models=models,
                requires_api_key=requires_api_key
            ))

        except Exception as e:
            providers.append(ProviderStatus(
                provider_type=provider_type.value,
                is_available=False,
                models=[],
                requires_api_key=provider_type != LLMProviderType.OLLAMA
            ))

    return providers

@router.post("/configure", response_model=Dict[str, Any])
async def configure_model(request: ModelConfigRequest):
    """
    Configure a specific model provider.
    This allows users to set up custom model configurations.
    """
    try:
        provider_type = LLMProviderType(request.provider_type)

        config = LLMConfig(
            provider_type=provider_type,
            model_name=request.model_name,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            api_key=request.api_key,
            base_url=request.base_url or settings.ollama_base_url
        )

        # Validate configuration
        provider = LLMProviderFactory.create_provider(config)
        is_available = await provider.check_availability()

        if not is_available:
            raise HTTPException(
                status_code=400,
                detail=f"Provider {provider_type.value} is not available with the given configuration"
            )

        # Register the provider
        provider_name = f"{provider_type.value}_{request.model_name}"
        llm_manager.register_provider(provider_name, provider, set_default=False)

        return {
            "status": "configured",
            "provider_name": provider_name,
            "provider_type": provider_type.value,
            "model_name": request.model_name,
            "is_available": True
        }

    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid provider type: {request.provider_type}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Configuration failed: {str(e)}")

@router.post("/select", response_model=Dict[str, Any])
async def select_model_for_repository(request: ModelSelectRequest):
    """
    Select the most appropriate model for a repository based on security requirements.
    """
    try:
        # Get repository information (in a real implementation, this would come from database)
        repo_info = {}
        if request.repo_id:
            # Mock repository info - in real implementation, fetch from database
            repo_info = {
                "id": request.repo_id,
                "name": request.repo_id.split('_')[-1] if '_' in request.repo_id else request.repo_id,
                "private": "private" in request.repo_id.lower(),
                "owner": {"type": "Organization" if "org" in request.repo_id.lower() else "User"},
                "description": "",
                "visibility": "private" if "private" in request.repo_id.lower() else "public"
            }

        # Assess security level
        security_level = model_selector.assess_repository_security(repo_info)

        # Allow security override for testing/admin purposes
        if request.security_override:
            try:
                security_level = SecurityLevel(request.security_override)
            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid security level: {request.security_override}"
                )

        # Parse preferred provider
        preferred_provider = None
        if request.preferred_provider:
            try:
                preferred_provider = LLMProviderType(request.preferred_provider)
            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid provider type: {request.preferred_provider}"
                )

        # Select provider
        selected_provider = await model_selector.select_provider_for_repository(
            repo_info, preferred_provider
        )

        if not selected_provider:
            raise HTTPException(
                status_code=404,
                detail="No suitable LLM provider found for the repository's security requirements"
            )

        # Get recommendations
        recommendations = model_selector.get_model_recommendations(security_level)

        return {
            "selected_provider": selected_provider.provider_type.value,
            "model_name": selected_provider.config.model_name,
            "security_level": security_level.value,
            "available_providers": [
                p.value for p in model_selector.get_available_providers_for_security(security_level)
            ],
            "recommendations": recommendations,
            "repo_assessment": {
                "security_level": security_level.value,
                "rationale": recommendations.get("reasoning", "")
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Model selection failed: {str(e)}")

@router.get("/security-policy")
async def get_security_policy():
    """Get the current security policy for model selection."""
    return model_selector.get_security_policy_summary()

@router.get("/registered-providers")
async def get_registered_providers():
    """Get list of currently registered providers."""
    providers = []
    for name, provider in llm_manager.providers.items():
        providers.append({
            "name": name,
            "type": provider.provider_type.value,
            "model": provider.config.model_name,
            "is_default": (name == llm_manager.default_provider)
        })

    return {"providers": providers, "default": llm_manager.default_provider}

@router.post("/set-default/{provider_name}")
async def set_default_provider(provider_name: str):
    """Set the default LLM provider."""
    if provider_name not in llm_manager.providers:
        raise HTTPException(status_code=404, detail=f"Provider '{provider_name}' not found")

    llm_manager.default_provider = provider_name
    return {"message": f"Default provider set to '{provider_name}'"}

@router.delete("/providers/{provider_name}")
async def remove_provider(provider_name: str):
    """Remove a configured provider."""
    if provider_name not in llm_manager.providers:
        raise HTTPException(status_code=404, detail=f"Provider '{provider_name}' not found")

    if provider_name == llm_manager.default_provider:
        # Find another provider to set as default
        remaining = [name for name in llm_manager.providers.keys() if name != provider_name]
        llm_manager.default_provider = remaining[0] if remaining else None

    del llm_manager.providers[provider_name]
    return {"message": f"Provider '{provider_name}' removed"}
