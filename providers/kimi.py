import json
import time
import uuid
import struct
import httpx
from typing import AsyncGenerator, List, Dict, Any
from .base import BaseProvider

class KimiProvider(BaseProvider):
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.kimi_url = config.get("ACTUAL_KIMI_URL")
        self.authorization = config.get("AUTHORIZATION")
        self.cookie_str = config.get("COOKIE_STR")
        self.headers = {
            "host": "www.kimi.com",
            "authorization": self.authorization,
            "connect-protocol-version": "1",
            "content-type": "application/connect+json",
            "origin": "https://www.kimi.com",
            "referer": "https://www.kimi.com/",
            "user-agent": config.get("USER_AGENT"),
            "x-msh-platform": "web",
            "x-msh-device-id": config.get("DEVICE_ID"),
        }

    def _pack_connect_frame(self, payload_dict: Dict[str, Any]) -> bytes:
        data = json.dumps(payload_dict, ensure_ascii=False).encode('utf-8')
        header = struct.pack(">BI", 0, len(data))
        return header + data

    async def chat_stream(self, messages: List[Dict[str, Any]], model: str) -> AsyncGenerator[str, None]:
        user_text = messages[-1]["content"] if messages else ""
        kimi_payload = {
            "chat_id": "", 
            "scenario": "SCENARIO_K2D5",
            "message": {
                "role": "user",
                "blocks": [{"text": {"content": user_text}}],
                "scenario": "SCENARIO_K2D5"
            },
            "options": {"thinking": "thinking" in model.lower()}
        }
        
        if "search" in model.lower():
            kimi_payload["tools"] = [{"type": "TOOL_TYPE_SEARCH", "search": {}}]

        client_chat_id = f"chatcmpl-{uuid.uuid4()}"
        cookies = {c.split('=')[0]: c.split('=')[1] for c in self.cookie_str.split('; ') if '=' in c}

        async with httpx.AsyncClient(http2=True, timeout=60.0, verify=False, trust_env=False) as client:
            try:
                async with client.stream(
                    "POST",
                    self.kimi_url,
                    content=self._pack_connect_frame(kimi_payload),
                    headers=self.headers,
                    cookies=cookies
                ) as resp:
                    if resp.status_code != 200:
                        yield f"data: {json.dumps({'error': f'HTTP {resp.status_code}'})}\n\n"
                        yield "data: [DONE]\n\n"
                        return

                    buffer = b""
                    async for chunk in resp.aiter_bytes():
                        buffer += chunk
                        while len(buffer) >= 5:
                            msg_len = struct.unpack(">I", buffer[1:5])[0]
                            if len(buffer) < 5 + msg_len:
                                break

                            raw_json = buffer[5:5+msg_len]
                            buffer = buffer[5+msg_len:]

                            try:
                                data = json.loads(raw_json)
                                content = ""
                                if "block" in data:
                                    content = data["block"].get("text", {}).get("content", "")
                                elif "result" in data:
                                    res = data["result"]
                                    if "choices" in res:
                                        delta = res["choices"][0].get("delta", {})
                                        content = delta.get("content", "") or delta.get("reasoning_content", "")
                                    elif "message" in res:
                                        blocks = res["message"].get("blocks", [])
                                        if blocks:
                                            content = blocks[0].get("text", {}).get("content", "")

                                if content:
                                    out = {
                                        "id": client_chat_id,
                                        "object": "chat.completion.chunk",
                                        "created": int(time.time()),
                                        "model": model,
                                        "choices": [{"index": 0, "delta": {"content": content}, "finish_reason": None}]
                                    }
                                    yield f"data: {json.dumps(out, ensure_ascii=False)}\n\n"
                            except:
                                continue
                    yield "data: [DONE]\n\n"
            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)})}\n\n"
                yield "data: [DONE]\n\n"

    async def chat(self, messages: List[Dict[str, Any]], model: str) -> Dict[str, Any]:
        # Simple non-streaming implementation using the stream generator
        full_content = ""
        client_chat_id = f"chatcmpl-{uuid.uuid4()}"
        async for chunk_str in self.chat_stream(messages, model):
            if chunk_str.startswith("data: "):
                data_str = chunk_str[6:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    data = json.loads(data_str)
                    if "choices" in data:
                        content = data["choices"][0]["delta"].get("content", "")
                        full_content += content
                except:
                    continue
        
        return {
            "id": client_chat_id,
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": full_content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        }
