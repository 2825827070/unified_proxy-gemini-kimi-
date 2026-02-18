# Unified LLM Reverse Proxy (Gemini & Kimi)

本项目整合了 Gemini 与 Kimi 的网页版 API 逆向代理，通过一个统一的端口提供服务，并采用标准的 OpenAI API 格式。

Gemini反代理的实现参考了[Gemini Web 转 OpenAI API](https://github.com/erxiansheng/gemininixiang/tree/main)实现方案，教程也请参考，目前嵌入个人学习项目中使用，如有侵权请告知。

## 技术简介

- **FastAPI**: 用于构建高性能的异步 API 接口。
- **Httpx**: 支持 HTTP/2 协议，满足 Kimi 的低延迟流式传输需求。
- **Gemini Web Reverse Engineering**: 基于网页端 cookie 模拟真实用户行为，支持图文对话及上下文。
- **Kimi Connect Protocol**: 模拟 Kimi 网页版的二进制协议，支持深度思考（Thinking）和联网搜索模式。

## 快速使用

### 1. 配置信息

所有配置均位于 `unified_proxy/config.json` 中。请根据各文件夹下的原配置信息进行填写。

核心配置项：

- `unified_api_key`: 你自己定义的用于访问本服务的 API Key（在 Header 中使用 `Bearer your_key`）。
- `port`: 统一对外的服务端口。
- `gemini`: 包含 Gemini 的 cookie、snlm0e、push_id 等信息。
- `kimi`: 包含 Kimi 的 Authorization、Cookie 字符串等。

### 2. 运行服务

进入 `unified_proxy` 目录并运行：

```bash
python main.py
```

### 3. API 使用规范

服务提供与 OpenAI 兼容的接口：

- **获取模型列表**:
  `GET /v1/models`
- **对话接口**:
  `POST /v1/chat/completions`

#### 示例请求 (Python):

```python
import requests

url = "http://localhost:8000/v1/chat/completions"
headers = {
    "Authorization": "Bearer sk-unified-proxy-123456",
    "Content-Type": "application/json"
}

data = {
    "model": "kimi-thinking", # 可选: gemini-3.0-flash, gemini-3.0-pro, kimi, kimi-thinking 等
    "messages": [{"role": "user", "content": "你好"}],
    "stream": True
}

response = requests.post(url, headers=headers, json=data, stream=True)
for line in response.iter_lines():
    if line:
        print(line.decode('utf-8'))
```

## 支持的模型名称

- **Gemini**: `gemini-3.0-flash`, `gemini-3.0-pro`, `gemini-3.0-flash-thinking`
- **Kimi**: `kimi`, `kimi-thinking` (深度思考), `kimi-search` (联网搜索)
