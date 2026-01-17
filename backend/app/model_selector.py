from typing import List, Dict, Any, Optional
from enum import Enum
from .llm_providers import LLMProviderType, LLMConfig, LLMProviderFactory, llm_manager
from .config import settings

class SecurityLevel(Enum):
    """Security levels for repositories."""
    PUBLIC = "public"      # Public repositories - can use any provider
    INTERNAL = "internal"  # Internal/company repos - prefer local models
    PRIVATE = "private"    # Private/sensitive repos - require local-only models
    HIGHLY_SENSITIVE = "highly_sensitive"  # Critical repos - local models only

class ModelSelector:
    """Selects appropriate LLM providers based on repository security requirements."""

    def __init__(self):
        self.provider_priorities = {
            SecurityLevel.PUBLIC: [
                LLMProviderType.OLLAMA,  # Primary for cost
                LLMProviderType.OPENAI,  # Fallback
                LLMProviderType.ANTHROPIC,  # Fallback
                LLMProviderType.GEMINI,  # Fallback
            ],
            SecurityLevel.INTERNAL: [
                LLMProviderType.OLLAMA,  # Prefer local for internal
                LLMProviderType.ANTHROPIC,  # Good privacy
                LLMProviderType.OPENAI,  # Fallback
                LLMProviderType.GEMINI,  # Fallback
            ],
            SecurityLevel.PRIVATE: [
                LLMProviderType.OLLAMA,  # Local only for private
            ],
            SecurityLevel.HIGHLY_SENSITIVE: [
                LLMProviderType.OLLAMA,  # Local only for sensitive
            ],
        }

        self.default_configs = {
            LLMProviderType.OLLAMA: LLMConfig(
                provider_type=LLMProviderType.OLLAMA,
                model_name=settings.default_llm_model,
                base_url=settings.ollama_base_url,
                temperature=0.1,
                max_tokens=2048,
            ),
            LLMProviderType.OPENAI: LLMConfig(
                provider_type=LLMProviderType.OPENAI,
                model_name="gpt-4",
                api_key=settings.__dict__.get("openai_api_key"),
                temperature=0.1,
                max_tokens=2048,
            ),
            LLMProviderType.ANTHROPIC: LLMConfig(
                provider_type=LLMProviderType.ANTHROPIC,
                model_name="claude-3-sonnet-20240229",
                api_key=settings.__dict__.get("anthropic_api_key"),
                temperature=0.1,
                max_tokens=2048,
            ),
            LLMProviderType.GEMINI: LLMConfig(
                provider_type=LLMProviderType.GEMINI,
                model_name="gemini-pro",
                api_key=settings.__dict__.get("gemini_api_key"),
                temperature=0.1,
                max_tokens=2048,
            ),
        }

    def assess_repository_security(self, repo_info: Dict[str, Any]) -> SecurityLevel:
        """
        Assess the security level of a repository based on its metadata.

        Args:
            repo_info: Repository information dictionary

        Returns:
            SecurityLevel for the repository
        """
        # Check if repository is private
        is_private = repo_info.get("private", False)

        # Check repository visibility
        visibility = repo_info.get("visibility", "public").lower()

        # Check if it contains sensitive keywords in name/description
        name = repo_info.get("name", "").lower()
        description = repo_info.get("description", "").lower()
        sensitive_keywords = [
            "secret", "confidential", "internal", "private", "sensitive",
            "security", "auth", "credential", "password", "token", "key"
        ]

        has_sensitive_content = any(
            keyword in name or keyword in description
            for keyword in sensitive_keywords
        )

        # Check owner type (organization vs personal)
        owner_type = repo_info.get("owner", {}).get("type", "User")

        # Determine security level
        if is_private or visibility in ["private", "internal"]:
            if has_sensitive_content or owner_type == "Organization":
                return SecurityLevel.HIGHLY_SENSITIVE
            else:
                return SecurityLevel.PRIVATE
        elif has_sensitive_content or owner_type == "Organization":
            return SecurityLevel.INTERNAL
        else:
            return SecurityLevel.PUBLIC

    def get_available_providers_for_security(self, security_level: SecurityLevel) -> List[LLMProviderType]:
        """
        Get available providers for a given security level.

        Args:
            security_level: Security level

        Returns:
            List of suitable provider types
        """
        return self.provider_priorities.get(security_level, [LLMProviderType.OLLAMA])

    async def select_provider_for_repository(self, repo_info: Dict[str, Any],
                                           preferred_provider: Optional[LLMProviderType] = None) -> Optional[LLMProvider]:
        """
        Select the most appropriate LLM provider for a repository.

        Args:
            repo_info: Repository information
            preferred_provider: User's preferred provider (optional)

        Returns:
            Selected LLMProvider instance or None if none available
        """
        security_level = self.assess_repository_security(repo_info)
        available_providers = self.get_available_providers_for_security(security_level)

        # If user has a preferred provider, try it first if it's allowed
        if preferred_provider and preferred_provider in available_providers:
            try:
                config = self.default_configs.get(preferred_provider)
                if config and config.api_key:  # Check if API key is available
                    provider = LLMProviderFactory.create_provider(config)
                    if await provider.check_availability():
                        return provider
            except Exception:
                pass  # Fall back to automatic selection

        # Try providers in priority order
        for provider_type in available_providers:
            try:
                config = self.default_configs.get(provider_type)
                if not config:
                    continue

                # Skip providers that require API keys if not available
                if provider_type != LLMProviderType.OLLAMA and not config.api_key:
                    continue

                provider = LLMProviderFactory.create_provider(config)
                if await provider.check_availability():
                    return provider

            except Exception:
                continue  # Try next provider

        return None  # No suitable provider found

    def get_model_recommendations(self, security_level: SecurityLevel) -> Dict[str, Any]:
        """
        Get model recommendations for a security level.

        Args:
            security_level: Security level

        Returns:
            Dictionary with recommendations
        """
        recommendations = {
            SecurityLevel.PUBLIC: {
                "primary": "Ollama (cost-effective)",
                "alternatives": ["OpenAI GPT-4", "Anthropic Claude", "Gemini Pro"],
                "reasoning": "Public repositories can use any provider based on cost/performance needs"
            },
            SecurityLevel.INTERNAL: {
                "primary": "Ollama (local processing)",
                "alternatives": ["Anthropic Claude", "OpenAI GPT-4"],
                "reasoning": "Internal repositories should prefer local models for data privacy"
            },
            SecurityLevel.PRIVATE: {
                "primary": "Ollama (local-only)",
                "alternatives": [],
                "reasoning": "Private repositories require local model processing only"
            },
            SecurityLevel.HIGHLY_SENSITIVE: {
                "primary": "Ollama (local-only)",
                "alternatives": [],
                "reasoning": "Highly sensitive repositories must use local models exclusively"
            }
        }

        return recommendations.get(security_level, recommendations[SecurityLevel.PUBLIC])

    def validate_provider_for_security(self, provider_type: LLMProviderType,
                                     security_level: SecurityLevel) -> bool:
        """
        Validate if a provider is allowed for a security level.

        Args:
            provider_type: Provider type to check
            security_level: Security level

        Returns:
            True if allowed
        """
        allowed_providers = self.get_available_providers_for_security(security_level)
        return provider_type in allowed_providers

    def get_security_policy_summary(self) -> Dict[str, Any]:
        """
        Get a summary of the security policies.

        Returns:
            Dictionary with policy information
        """
        return {
            "policies": {
                level.value: {
                    "allowed_providers": [p.value for p in providers],
                    "recommendations": self.get_model_recommendations(level)
                }
                for level, providers in self.provider_priorities.items()
            },
            "assessment_criteria": [
                "Repository visibility (public/private)",
                "Content sensitivity keywords",
                "Owner type (organization/personal)",
                "Repository metadata analysis"
            ],
            "local_processing_required": [
                SecurityLevel.PRIVATE.value,
                SecurityLevel.HIGHLY_SENSITIVE.value
            ]
        }

# Global model selector instance
model_selector = ModelSelector()
