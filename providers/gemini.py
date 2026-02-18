import json
import time
import uuid
from typing import AsyncGenerator, List, Dict, Any
from .base import BaseProvider
from client import GeminiClient

class GeminiProvider(BaseProvider):
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        proxy = config.get("PROXY_URL") or None
        media_base_url = config.get("MEDIA_BASE_URL", f"http://localhost:{config.get('PORT', 8000)}")
        
        client_kwargs = {
            "secure_1psid": config.get("SECURE_1PSID"),
            "secure_1psidts": config.get("SECURE_1PSIDTS"),
            "secure_1psidcc": config.get("SECURE_1PSIDCC"),
            "snlm0e": config.get("SNLM0E"),
            "push_id": config.get("PUSH_ID"),
            "cookies_str": config.get("FULL_COOKIE"),
            "model_ids": config.get("MODEL_IDS"),
            "debug": config.get("DEBUG", True),
            "media_base_url": media_base_url,
            "trust_env": config.get("PROXY_TRUST_ENV", True),
        }
        if proxy:
            client_kwargs["proxy"] = proxy
            
        self.client = GeminiClient(**client_kwargs)

    def reset(self):
        self.client.reset()

    async def refresh(self):
        return await self.client.async_refresh_tokens()

    async def chat_stream(self, messages: List[Dict[str, Any]], model: str) -> AsyncGenerator[str, None]:
        # Send initial role chunk
        completion_id = f"chatcmpl-{uuid.uuid4().hex[:8]}"
        created_time = int(time.time())
        chunk_data = {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created_time,
            "model": model,
            "choices": [{
                "index": 0,
                "delta": {"role": "assistant"},
                "finish_reason": None,
            }],
        }
        yield f"data: {json.dumps(chunk_data)}\n\n"
        
        async for chunk in self.client.chat_stream(messages=messages, model=model):
            yield chunk

    async def chat(self, messages: List[Dict[str, Any]], model: str) -> Dict[str, Any]:
        response = self.client.chat(messages=messages, model=model)
        completion_id = f"chatcmpl-{uuid.uuid4().hex[:8]}"
        
        return {
            "id": completion_id,
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{
                "index": 0, 
                "message": {
                    "role": "assistant", 
                    "content": response.choices[0].message.content
                }, 
                "finish_reason": "stop"
            }],
            "usage": {
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens,
            }
        }
