import json
import os
from fastapi import FastAPI, Request, HTTPException, Depends, Header
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Dict, Any, Optional, Union

from providers.gemini import GeminiProvider
from providers.kimi import KimiProvider
import hashlib
import asyncio

# Load configuration
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    config = json.load(f)

UNIFIED_API_KEY = config.get("unified_api_key")
PORT = config.get("port", 8000)
HOST = config.get("host", "0.0.0.0")

app = FastAPI(title="Unified LLM Reverse Proxy")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize providers
providers = {}
if config.get("gemini", {}).get("enabled"):
    gemini_config = config["gemini"].copy()
    if "PORT" not in gemini_config:
        gemini_config["PORT"] = PORT
    providers["gemini"] = GeminiProvider(gemini_config)
if config.get("kimi", {}).get("enabled"):
    providers["kimi"] = KimiProvider(config["kimi"])

_gemini_last_hash = ""

def get_user_messages_hash(messages: List[Dict[str, Any]]) -> str:
    content_str = ""
    for m in messages:
        role = m.get("role", "")
        if role != "user":
            continue
        content = m.get("content", "")
        if isinstance(content, list):
            text_parts = [item.get("text", "") for item in content if item.get("type") == "text"]
            content_str += f"{' '.join(text_parts)}|"
        else:
            content_str += f"{content}|"
    return hashlib.md5(content_str.encode()).hexdigest()

def is_continuation(current_messages: List[Dict[str, Any]], last_hash: str) -> bool:
    if not last_hash:
        return False
    user_indices = [i for i, m in enumerate(current_messages) if m.get("role") == "user"]
    if len(user_indices) <= 1:
        return False
    last_user_idx = user_indices[-1]
    prev_messages = current_messages[:last_user_idx]
    prev_hash = get_user_messages_hash(prev_messages)
    return prev_hash == last_hash

@app.on_event("startup")
async def startup_event():
    if "gemini" in providers:
        async def background_refresh():
            while True:
                try:
                    await asyncio.sleep(1200) # 20 minutes
                    await providers["gemini"].refresh()
                except asyncio.CancelledError:
                    break
                except Exception:
                    await asyncio.sleep(60)
        asyncio.create_task(background_refresh())
        print("Started Gemini token background refresh task")

async def verify_token(authorization: str = Header(None)):
    if not UNIFIED_API_KEY:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    token = authorization[7:]
    if token != UNIFIED_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")

class ChatRequest(BaseModel):
    model: str
    messages: List[Dict[str, Any]]
    stream: Optional[bool] = False
    
    class Config:
        extra = "ignore"

@app.get("/v1/models")
async def list_models(token_verified: None = Depends(verify_token)):
    models = []
    if "gemini" in providers:
        models.extend([
            {"id": "gemini-3.0-flash", "object": "model", "owned_by": "google"},
            {"id": "gemini-3.0-pro", "object": "model", "owned_by": "google"},
            {"id": "gemini-3.0-flash-thinking", "object": "model", "owned_by": "google"},
        ])
    if "kimi" in providers:
        models.extend([
            {"id": "kimi", "object": "model", "owned_by": "moonshot"},
            {"id": "kimi-thinking", "object": "model", "owned_by": "moonshot"},
            {"id": "kimi-search", "object": "model", "owned_by": "moonshot"},
        ])
    return {"object": "list", "data": models}

@app.post("/v1/chat/completions")
async def chat_completions(request: ChatRequest, token_verified: None = Depends(verify_token)):
    global _gemini_last_hash
    model_id = request.model.lower()
    
    provider_name = "gemini" if ("gemini" in model_id and "gemini" in providers) else "kimi" if ("kimi" in model_id and "kimi" in providers) else None
    
    if not provider_name:
        if "gemini" in providers:
            provider_name = "gemini"
        elif "kimi" in providers:
            provider_name = "kimi"
        else:
            raise HTTPException(status_code=500, detail="No providers configured")

    provider = providers[provider_name]
    
    if provider_name == "gemini":
        if not is_continuation(request.messages, _gemini_last_hash):
            provider.reset()
        _gemini_last_hash = get_user_messages_hash(request.messages)

    try:
        if request.stream:
            return StreamingResponse(
                provider.chat_stream(request.messages, request.model),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )
        else:
            response_data = await provider.chat(request.messages, request.model)
            return JSONResponse(content=response_data)
    except Exception as e:
        error_msg = str(e)
        if provider_name == "gemini" and any(kw in error_msg.lower() for kw in ["token", "cookie", "401", "403", "expired"]):
            await provider.refresh()
            provider.reset()
            error_msg = f"Token refreshed, please retry. Original error: {error_msg}"
        raise HTTPException(status_code=500, detail=error_msg)

if __name__ == "__main__":
    import uvicorn
    print(f"Server starting on {HOST}:{PORT}")
    uvicorn.run(app, host=HOST, port=PORT)
