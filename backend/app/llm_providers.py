import json
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, AsyncGenerator
from dataclasses import dataclass
from enum import Enum

class LLMProviderType(Enum):
    OLLAMA = "ollama"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"

@dataclass
class LLMConfig:
    """Configuration for LLM providers."""
    provider_type: LLMProviderType
    model_name: str
    temperature: float = 0.1
    max_tokens: int = 2048
    top_p: float = 0.9
    frequency_penalty: float = 0.0
    presence_penalty: float = 0.0
    api_key: Optional[str] = None
    base_url: Optional[str] = None

@dataclass
class LLMResponse:
    """Response from LLM provider."""
    content: str
    usage: Dict[str, int]  # tokens used
    finish_reason: str
    metadata: Dict[str, Any]

class LLMProvider(ABC):
    """Abstract base class for LLM providers."""

    def __init__(self, config: LLMConfig):
        self.config = config

    @abstractmethod
    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """
        Generate text using the LLM.

        Args:
            prompt: Input prompt
            **kwargs: Additional parameters

        Returns:
            LLMResponse with generated content
        """
        pass

    @abstractmethod
    async def generate_stream(self, prompt: str, **kwargs) -> AsyncGenerator[str, None]:
        """
        Generate text using the LLM with streaming.

        Args:
            prompt: Input prompt
            **kwargs: Additional parameters

        Yields:
            Text chunks as they are generated
        """
        pass

    @abstractmethod
    async def check_availability(self) -> bool:
        """
        Check if the LLM provider is available.

        Returns:
            True if available
        """
        pass

    @abstractmethod
    async def get_available_models(self) -> List[str]:
        """
        Get list of available models from this provider.

        Returns:
            List of model names
        """
        pass

    @property
    @abstractmethod
    def provider_type(self) -> LLMProviderType:
        """Get the provider type."""
        pass

    async def embed_texts(self, texts: List[str]) -> Optional[List[List[float]]]:
        """
        Generate embeddings for texts (if supported by provider).

        Args:
            texts: List of texts to embed

        Returns:
            List of embedding vectors or None if not supported
        """
        return None

class OpenAIProvider(LLMProvider):
    """OpenAI LLM provider."""

    def __init__(self, config: LLMConfig):
        super().__init__(config)
        if not config.api_key:
            raise ValueError("OpenAI API key is required")
        import openai
        self.client = openai.AsyncOpenAI(api_key=config.api_key)

    @property
    def provider_type(self) -> LLMProviderType:
        return LLMProviderType.OPENAI

    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text using OpenAI."""
        try:
            messages = [{"role": "user", "content": prompt}]
            response = await self.client.chat.completions.create(
                model=self.config.model_name,
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                top_p=self.config.top_p,
                frequency_penalty=self.config.frequency_penalty,
                presence_penalty=self.config.presence_penalty,
            )

            choice = response.choices[0]
            return LLMResponse(
                content=choice.message.content,
                usage={
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens
                },
                finish_reason=choice.finish_reason,
                metadata={
                    "model": response.model,
                    "created": response.created
                }
            )

        except Exception as e:
            raise RuntimeError(f"OpenAI generation failed: {str(e)}")

    async def generate_stream(self, prompt: str, **kwargs) -> AsyncGenerator[str, None]:
        """Generate text with streaming using OpenAI."""
        try:
            messages = [{"role": "user", "content": prompt}]
            stream = await self.client.chat.completions.create(
                model=self.config.model_name,
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                stream=True,
            )

            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        except Exception as e:
            raise RuntimeError(f"OpenAI streaming failed: {str(e)}")

    async def check_availability(self) -> bool:
        """Check if OpenAI API is available."""
        try:
            # Simple test request
            await self.client.models.list()
            return True
        except:
            return False

    async def get_available_models(self) -> List[str]:
        """Get available models from OpenAI."""
        try:
            models = await self.client.models.list()
            return [model.id for model in models.data if "gpt" in model.id]
        except:
            return ["gpt-3.5-turbo", "gpt-4"]  # Fallback

class AnthropicProvider(LLMProvider):
    """Anthropic Claude LLM provider."""

    def __init__(self, config: LLMConfig):
        super().__init__(config)
        if not config.api_key:
            raise ValueError("Anthropic API key is required")
        import anthropic
        self.client = anthropic.AsyncAnthropic(api_key=config.api_key)

    @property
    def provider_type(self) -> LLMProviderType:
        return LLMProviderType.ANTHROPIC

    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text using Anthropic Claude."""
        try:
            response = await self.client.messages.create(
                model=self.config.model_name,
                max_tokens=self.config.max_tokens,
                temperature=self.config.temperature,
                top_p=self.config.top_p,
                messages=[{"role": "user", "content": prompt}]
            )

            return LLMResponse(
                content=response.content[0].text,
                usage={
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                    "total_tokens": response.usage.input_tokens + response.usage.output_tokens
                },
                finish_reason=response.stop_reason,
                metadata={
                    "model": response.model,
                    "stop_reason": response.stop_reason
                }
            )

        except Exception as e:
            raise RuntimeError(f"Anthropic generation failed: {str(e)}")

    async def generate_stream(self, prompt: str, **kwargs) -> AsyncGenerator[str, None]:
        """Generate text with streaming using Anthropic."""
        try:
            stream = await self.client.messages.create(
                model=self.config.model_name,
                max_tokens=self.config.max_tokens,
                temperature=self.config.temperature,
                stream=True,
                messages=[{"role": "user", "content": prompt}]
            )

            async for chunk in stream:
                if chunk.type == "content_block_delta" and hasattr(chunk.delta, 'text'):
                    yield chunk.delta.text

        except Exception as e:
            raise RuntimeError(f"Anthropic streaming failed: {str(e)}")

    async def check_availability(self) -> bool:
        """Check if Anthropic API is available."""
        try:
            # Simple test request
            await self.client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=10,
                messages=[{"role": "user", "content": "test"}]
            )
            return True
        except:
            return False

    async def get_available_models(self) -> List[str]:
        """Get available models from Anthropic."""
        # Anthropic doesn't have a models list endpoint, return known models
        return ["claude-3-opus-20240229", "claude-3-sonnet-20240229", "claude-3-haiku-20240307"]

class GeminiProvider(LLMProvider):
    """Google Gemini LLM provider."""

    def __init__(self, config: LLMConfig):
        super().__init__(config)
        if not config.api_key:
            raise ValueError("Gemini API key is required")
        import google.generativeai as genai
        genai.configure(api_key=config.api_key)
        self.client = genai.GenerativeModel(self.config.model_name)

    @property
    def provider_type(self) -> LLMProviderType:
        return LLMProviderType.GEMINI

    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text using Gemini."""
        try:
            response = await self.client.generate_content_async(prompt)

            return LLMResponse(
                content=response.text,
                usage={
                    "prompt_tokens": response.usage_metadata.prompt_token_count,
                    "completion_tokens": response.usage_metadata.candidates_token_count,
                    "total_tokens": response.usage_metadata.total_token_count
                },
                finish_reason="stop",  # Gemini doesn't provide finish reasons in the same way
                metadata={
                    "model": self.config.model_name,
                    "candidates": len(response.candidates) if response.candidates else 0
                }
            )

        except Exception as e:
            raise RuntimeError(f"Gemini generation failed: {str(e)}")

    async def generate_stream(self, prompt: str, **kwargs) -> AsyncGenerator[str, None]:
        """Generate text with streaming using Gemini."""
        try:
            response = await self.client.generate_content_async(prompt, stream=True)

            async for chunk in response:
                if chunk.text:
                    yield chunk.text

        except Exception as e:
            raise RuntimeError(f"Gemini streaming failed: {str(e)}")

    async def check_availability(self) -> bool:
        """Check if Gemini API is available."""
        try:
            # Simple test request
            await self.client.generate_content_async("test")
            return True
        except:
            return False

    async def get_available_models(self) -> List[str]:
        """Get available models from Gemini."""
        import google.generativeai as genai
        try:
            models = genai.list_models()
            return [model.name for model in models if "gemini" in model.name]
        except:
            return ["gemini-pro", "gemini-pro-vision"]  # Fallback

class OllamaProvider(LLMProvider):
    """Ollama LLM provider."""

    def __init__(self, config: LLMConfig):
        super().__init__(config)
        import httpx
        self.client = httpx.AsyncClient(timeout=120.0)

    @property
    def provider_type(self) -> LLMProviderType:
        return LLMProviderType.OLLAMA

    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text using Ollama."""
        url = f"{self.config.base_url}/api/generate"

        payload = {
            "model": self.config.model_name,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self.config.temperature,
                "top_p": self.config.top_p,
                "num_predict": self.config.max_tokens,
                "frequency_penalty": self.config.frequency_penalty,
                "presence_penalty": self.config.presence_penalty,
            }
        }
        payload["options"].update(kwargs.get("options", {}))

        try:
            response = await self.client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()

            return LLMResponse(
                content=data.get("response", ""),
                usage={
                    "prompt_tokens": data.get("prompt_eval_count", 0),
                    "completion_tokens": data.get("eval_count", 0),
                    "total_tokens": data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
                },
                finish_reason=data.get("done_reason", "stop"),
                metadata={
                    "model": data.get("model"),
                    "total_duration": data.get("total_duration"),
                    "load_duration": data.get("load_duration"),
                    "prompt_eval_duration": data.get("prompt_eval_duration"),
                    "eval_duration": data.get("eval_duration")
                }
            )

        except Exception as e:
            raise RuntimeError(f"Ollama generation failed: {str(e)}")

    async def generate_stream(self, prompt: str, **kwargs) -> AsyncGenerator[str, None]:
        """Generate text with streaming using Ollama."""
        url = f"{self.config.base_url}/api/generate"

        payload = {
            "model": self.config.model_name,
            "prompt": prompt,
            "stream": True,
            "options": {
                "temperature": self.config.temperature,
                "top_p": self.config.top_p,
                "num_predict": self.config.max_tokens,
            }
        }
        payload["options"].update(kwargs.get("options", {}))

        try:
            async with self.client.stream("POST", url, json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line.strip():
                        try:
                            data = json.loads(line)
                            if "response" in data:
                                yield data["response"]
                            if data.get("done", False):
                                break
                        except json.JSONDecodeError:
                            continue

        except Exception as e:
            raise RuntimeError(f"Ollama streaming failed: {str(e)}")

    async def check_availability(self) -> bool:
        """Check if Ollama is available."""
        try:
            response = await self.client.get(f"{self.config.base_url}/api/tags")
            return response.status_code == 200
        except:
            return False

    async def get_available_models(self) -> List[str]:
        """Get available models from Ollama."""
        try:
            response = await self.client.get(f"{self.config.base_url}/api/tags")
            if response.status_code == 200:
                data = response.json()
                return [model["name"] for model in data.get("models", [])]
            return []
        except:
            return []

class LLMProviderFactory:
    """Factory for creating LLM providers."""

    @staticmethod
    def create_provider(config: LLMConfig) -> LLMProvider:
        """Create an LLM provider instance."""
        if config.provider_type == LLMProviderType.OLLAMA:
            return OllamaProvider(config)
        elif config.provider_type == LLMProviderType.OPENAI:
            return OpenAIProvider(config)
        elif config.provider_type == LLMProviderType.ANTHROPIC:
            return AnthropicProvider(config)
        elif config.provider_type == LLMProviderType.GEMINI:
            return GeminiProvider(config)
        else:
            raise ValueError(f"Unknown provider type: {config.provider_type}")

class LLMManager:
    """Manager for LLM providers with fallback support."""

    def __init__(self):
        self.providers: Dict[str, LLMProvider] = {}
        self.default_provider: Optional[str] = None

    def register_provider(self, name: str, provider: LLMProvider, set_default: bool = False):
        """Register an LLM provider."""
        self.providers[name] = provider
        if set_default or self.default_provider is None:
            self.default_provider = name

    def get_provider(self, name: Optional[str] = None) -> LLMProvider:
        """Get an LLM provider by name."""
        provider_name = name or self.default_provider
        if not provider_name or provider_name not in self.providers:
            raise ValueError(f"Provider '{provider_name}' not found")
        return self.providers[provider_name]

    async def generate(self, prompt: str, provider: Optional[str] = None, **kwargs) -> LLMResponse:
        """Generate text using specified or default provider."""
        provider_instance = self.get_provider(provider)
        return await provider_instance.generate(prompt, **kwargs)

    async def generate_with_fallback(self, prompt: str, providers: List[str] = None, **kwargs) -> LLMResponse:
        """Generate text with fallback to other providers if primary fails."""
        if providers is None:
            providers = list(self.providers.keys())

        last_error = None
        for provider_name in providers:
            try:
                provider = self.get_provider(provider_name)
                if await provider.check_availability():
                    return await provider.generate(prompt, **kwargs)
            except Exception as e:
                last_error = e
                continue

        raise RuntimeError(f"All providers failed. Last error: {last_error}")

# Global LLM manager instance
llm_manager = LLMManager()
