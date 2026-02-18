from abc import ABC, abstractmethod
from typing import AsyncGenerator, List, Dict, Any

class BaseProvider(ABC):
    @abstractmethod
    async def chat_stream(self, messages: List[Dict[str, Any]], model: str) -> AsyncGenerator[str, None]:
        """
        OpenAI-compatible streaming response generator.
        Should yield 'data: {...}\n\n' strings.
        """
        pass

    @abstractmethod
    async def chat(self, messages: List[Dict[str, Any]], model: str) -> Dict[str, Any]:
        """
        OpenAI-compatible non-streaming response.
        """
        pass
