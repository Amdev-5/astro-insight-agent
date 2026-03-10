"""LLM Provider abstraction supporting Claude, Gemini, OpenAI, Ollama, and Stub."""

from abc import ABC, abstractmethod
import json
import logging

from .config import get_settings

logger = logging.getLogger(__name__)


class BaseLLMProvider(ABC):
    @abstractmethod
    async def generate(self, system_prompt: str, user_message: str) -> str:
        ...

    @abstractmethod
    async def generate_structured(self, system_prompt: str, user_message: str) -> dict:
        """Generate a JSON-structured response."""
        ...


class AnthropicProvider(BaseLLMProvider):
    def __init__(self):
        import anthropic
        settings = get_settings()
        self.client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.model = settings.anthropic_model

    async def generate(self, system_prompt: str, user_message: str) -> str:
        response = await self.client.messages.create(
            model=self.model,
            max_tokens=1024,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        return response.content[0].text

    async def generate_structured(self, system_prompt: str, user_message: str) -> dict:
        response = await self.client.messages.create(
            model=self.model,
            max_tokens=512,
            system=system_prompt + "\n\nRespond ONLY with valid JSON, no markdown.",
            messages=[{"role": "user", "content": user_message}],
        )
        text = response.content[0].text.strip()
        # Strip markdown code fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
        return json.loads(text)


class GeminiProvider(BaseLLMProvider):
    def __init__(self):
        from google import genai
        settings = get_settings()
        self.client = genai.Client(api_key=settings.gemini_api_key)
        self.model = settings.gemini_model

    async def generate(self, system_prompt: str, user_message: str) -> str:
        from google.genai import types
        response = self.client.models.generate_content(
            model=self.model,
            contents=user_message,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                max_output_tokens=1024,
                temperature=0.7,
            ),
        )
        return response.text

    async def generate_structured(self, system_prompt: str, user_message: str) -> dict:
        from google.genai import types
        response = self.client.models.generate_content(
            model=self.model,
            contents=user_message,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt + "\n\nRespond ONLY with valid JSON, no markdown.",
                max_output_tokens=512,
                temperature=0.2,
                response_mime_type="application/json",
            ),
        )
        text = response.text.strip()
        return json.loads(text)


class OpenAIProvider(BaseLLMProvider):
    def __init__(self):
        from openai import AsyncOpenAI
        settings = get_settings()
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_model

    async def generate(self, system_prompt: str, user_message: str) -> str:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            max_tokens=1024,
        )
        return response.choices[0].message.content

    async def generate_structured(self, system_prompt: str, user_message: str) -> dict:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt + "\n\nRespond ONLY with valid JSON."},
                {"role": "user", "content": user_message},
            ],
            max_tokens=512,
            response_format={"type": "json_object"},
        )
        return json.loads(response.choices[0].message.content)


class OllamaProvider(BaseLLMProvider):
    def __init__(self):
        import httpx
        settings = get_settings()
        self.base_url = settings.ollama_base_url
        self.model = settings.ollama_model
        self.client = httpx.AsyncClient(timeout=60.0)

    async def generate(self, system_prompt: str, user_message: str) -> str:
        response = await self.client.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                "stream": False,
            },
        )
        return response.json()["message"]["content"]

    async def generate_structured(self, system_prompt: str, user_message: str) -> dict:
        text = await self.generate(
            system_prompt + "\n\nRespond ONLY with valid JSON, no markdown.", user_message
        )
        text = text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
        return json.loads(text)


class StubProvider(BaseLLMProvider):
    """Mock provider for testing without API keys."""

    async def generate(self, system_prompt: str, user_message: str) -> str:
        return (
            "This is a stub response. Configure a real LLM provider "
            "(anthropic/gemini/openai/ollama) in your .env file for actual astrological insights."
        )

    async def generate_structured(self, system_prompt: str, user_message: str) -> dict:
        return {
            "intent": "astro_query",
            "needs_retrieval": True,
            "retrieval_query": "general astrology guidance",
            "confidence": 0.5,
        }


_PROVIDERS = {
    "anthropic": AnthropicProvider,
    "gemini": GeminiProvider,
    "openai": OpenAIProvider,
    "ollama": OllamaProvider,
    "stub": StubProvider,
}

_instance: BaseLLMProvider | None = None


def get_llm_provider() -> BaseLLMProvider:
    global _instance
    if _instance is None:
        settings = get_settings()
        provider_cls = _PROVIDERS.get(settings.llm_provider)
        if provider_cls is None:
            raise ValueError(
                f"Unknown LLM provider: {settings.llm_provider}. "
                f"Choose from: {list(_PROVIDERS.keys())}"
            )
        _instance = provider_cls()
        logger.info(f"Initialized LLM provider: {settings.llm_provider}")
    return _instance


def reset_provider():
    """Reset cached provider (useful for testing)."""
    global _instance
    _instance = None
