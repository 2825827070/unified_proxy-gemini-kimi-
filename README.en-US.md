# Unified LLM Reverse Proxy (Gemini & Kimi)

This project integrates reverse proxies for the web versions of Gemini and Kimi, providing services through a single unified port using the standard OpenAI API format.

The Gemini reverse proxy implementation is based on the [Gemini Web to OpenAI API](https://github.com/erxiansheng/gemininixiang/tree/main) solution; please refer to its tutorials as well. Currently, this is embedded in a personal learning project; please let me know if there are any copyright infringements.

## Technical Overview

- **FastAPI**: Used to build high-performance asynchronous API interfaces.
- **Httpx**: Supports the HTTP/2 protocol to meet Kimi's low-latency streaming requirements.
- **Gemini Web Reverse Engineering**: Simulates real user behavior based on web cookies, supporting text-and-image dialogues and context.
- **Kimi Connect Protocol**: Simulates Kimi's web version binary protocol, supporting Thinking mode and web search.

## Quick Start

### 1. Configuration

All configurations are located in `unified_proxy/config.json`. Please fill them in according to the original configuration information in each folder.

Core configuration items:

- `unified_api_key`: An API Key you define for accessing this service (use `Bearer your_key` in the Header).
- `port`: The unified external service port.
- `gemini`: Contains Gemini's cookie, snlm0e, push_id, etc.
- `kimi`: Contains Kimi's Authorization, Cookie strings, etc.

### 2. Running the Service

Enter the `unified_proxy` directory and run:

```bash
python main.py
```

### 3. API Usage Specification

The service provides OpenAI-compatible interfaces:

- **Get Model List**:
  `GET /v1/models`
- **Chat Interface**:
  `POST /v1/chat/completions`

#### Example Request (Python):

```python
import requests

url = "http://localhost:8000/v1/chat/completions"
headers = {
    "Authorization": "Bearer sk-unified-proxy-123456",
    "Content-Type": "application/json"
}

data = {
    "model": "kimi-thinking", # Options: gemini-3.0-flash, gemini-3.0-pro, kimi, kimi-thinking, etc.
    "messages": [{"role": "user", "content": "Hello"}],
    "stream": True
}

response = requests.post(url, headers=headers, json=data, stream=True)
for line in response.iter_lines():
    if line:
        print(line.decode('utf-8'))
```

## Supported Model Names

- **Gemini**: `gemini-3.0-flash`, `gemini-3.0-pro`, `gemini-3.0-flash-thinking`
- **Kimi**: `kimi`, `kimi-thinking` (Deep Thinking), `kimi-search` (Web Search)
