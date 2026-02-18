"""
Gemini Web Reverse Engineering Client
支持图文请求、上下文对话，OpenAI 格式输入输出
手动配置 token，无需代码登录
"""

import re
import json
import random
import string
import base64
import uuid
import httpx
from typing import Optional, List, Dict, Any, Union
from dataclasses import dataclass, field
from datetime import datetime
import time


class CookieExpiredError(Exception):
    """Cookie 过期或无效异常"""
    pass


class ImageUploadError(Exception):
    """图片上传失败异常"""
    pass


@dataclass
class Message:
    """OpenAI 格式消息"""
    role: str
    content: Union[str, List[Dict[str, Any]]]


@dataclass
class ChatCompletionChoice:
    index: int
    message: Message
    finish_reason: str = "stop"


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class ChatCompletionResponse:
    """OpenAI 格式响应"""
    id: str
    object: str = "chat.completion"
    created: int = 0
    model: str = "gemini-web"
    choices: List[ChatCompletionChoice] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "object": self.object,
            "created": self.created,
            "model": self.model,
            "choices": [
                {
                    "index": c.index,
                    "message": {"role": c.message.role, "content": c.message.content},
                    "finish_reason": c.finish_reason
                }
                for c in self.choices
            ],
            "usage": {
                "prompt_tokens": self.usage.prompt_tokens,
                "completion_tokens": self.usage.completion_tokens,
                "total_tokens": self.usage.total_tokens
            }
        }

class GeminiClient:
    """
    Gemini 网页版逆向客户端
    """
    
    BASE_URL = "https://gemini.google.com"
    
    def __init__(
        self,
        secure_1psid: str,
        secure_1psidts: str = None,
        secure_1psidcc: str = None,
        snlm0e: str = None,
        bl: str = None,
        cookies_str: str = None,
        push_id: str = None,
        model_ids: dict = None,
        debug: bool = False,
        media_base_url: str = None,
        trust_env: bool = True,
        proxy: str = None,
    ):
        """
        初始化客户端 - 手动填写 token
        
        Args:
            secure_1psid: __Secure-1PSID cookie (必填)
            secure_1psidts: __Secure-1PSIDTS cookie (推荐)
            secure_1psidcc: __Secure-1PSIDCC cookie (推荐)
            snlm0e: SNlM0e token (必填，从页面源码获取)
            bl: BL 版本号 (可选，自动获取)
            cookies_str: 完整 cookie 字符串 (可选，替代单独设置)
            push_id: Push ID for image upload (必填用于图片上传)
            model_ids: 模型 ID 映射 {"flash": "xxx", "pro": "xxx", "thinking": "xxx"}
            debug: 是否打印调试信息
            media_base_url: 媒体文件的基础 URL (如 http://localhost:8000)，用于构建完整的媒体访问 URL
            proxy: 代理服务器地址 (如 http://127.0.0.1:7897)
        """
        self.secure_1psid = secure_1psid
        self.secure_1psidts = secure_1psidts
        self.secure_1psidcc = secure_1psidcc
        self.snlm0e = snlm0e
        self.bl = bl
        self.push_id = push_id
        self.debug = debug
        self.media_base_url = media_base_url or ""
        self.proxy = proxy
        
        # 模型 ID 映射 (用于请求头选择模型)
        self.model_ids = model_ids or {
            "flash": "56fdd199312815e2",
            "pro": "e6fa609c3fa255c0",
            "thinking": "e051ce1aa80aa576",
        }
        
        self.session = httpx.Client(
            timeout=1220.0,
            follow_redirects=True,
            trust_env=trust_env,
            proxy=proxy,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                "Origin": self.BASE_URL,
                "Referer": f"{self.BASE_URL}/",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Sec-Ch-Ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
                "Sec-Ch-Ua-Mobile": "?0",
                "Sec-Ch-Ua-Platform": '"Windows"',
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-site",
            },
        )
        
        # 异步客户端用于流式请求
        self.async_session = httpx.AsyncClient(
            timeout=1220.0,
            follow_redirects=True,
            trust_env=trust_env,
            proxy=proxy,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                "Origin": self.BASE_URL,
                "Referer": f"{self.BASE_URL}/",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Sec-Ch-Ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
                "Sec-Ch-Ua-Mobile": "?0",
                "Sec-Ch-Ua-Platform": '"Windows"',
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-site",
            },
        )
        
        # 设置 cookies (同时设置到两个客户端)
        if cookies_str:
            self._set_cookies_from_string(cookies_str)
        else:
            for sess in [self.session, self.async_session]:
                sess.cookies.set("__Secure-1PSID", secure_1psid, domain=".google.com")
                if secure_1psidts:
                    sess.cookies.set("__Secure-1PSIDTS", secure_1psidts, domain=".google.com")
                if secure_1psidcc:
                    sess.cookies.set("__Secure-1PSIDCC", secure_1psidcc, domain=".google.com")
        
        # 会话上下文
        self.conversation_id: str = ""
        self.response_id: str = ""
        self.choice_id: str = ""
        self.request_count: int = 0
        
        # 消息历史
        self.messages: List[Message] = []
        
        # 验证必填参数
        if not self.snlm0e:
            raise ValueError(
                "SNlM0e 是必填参数！\n"
                "获取方法:\n"
                "1. 打开 https://gemini.google.com 并登录\n"
                "2. F12 -> 查看页面源代码 (Ctrl+U)\n"
                "3. 搜索 'SNlM0e' 找到类似: \"SNlM0e\":\"xxxxxx\"\n"
                "4. 复制引号内的值"
            )
        
        # 自动获取 bl（使用默认值，避免初始化时阻塞）
        if not self.bl:
            # 先用默认值，后续异步更新
            self.bl = "boq_assistant-bard-web-server_20241209.00_p0"
            self._bl_fetched = False
        else:
            self._bl_fetched = True
    
    def _set_cookies_from_string(self, cookies_str: str):
        """从完整 cookie 字符串解析"""
        for item in cookies_str.split(";"):
            item = item.strip()
            if "=" in item:
                key, value = item.split("=", 1)
                for sess in [self.session, self.async_session]:
                    sess.cookies.set(key.strip(), value.strip(), domain=".google.com")
    
    def _fetch_bl(self):
        """获取 BL 版本号"""
        try:
            resp = self.session.get(self.BASE_URL)
            match = re.search(r'"cfb2h":"([^"]+)"', resp.text)
            self.bl = match.group(1) if match else "boq_assistant-bard-web-server_20241209.00_p0"
        except Exception:
            self.bl = "boq_assistant-bard-web-server_20241209.00_p0"

    async def _async_fetch_bl(self):
        """异步获取 BL 版本号"""
        try:
            resp = await self.async_session.get(self.BASE_URL)
            match = re.search(r'"cfb2h":"([^"]+)"', resp.text)
            self.bl = match.group(1) if match else "boq_assistant-bard-web-server_20241209.00_p0"
        except Exception:
            self.bl = "boq_assistant-bard-web-server_20241209.00_p0"

    def refresh_tokens(self) -> dict:
        """刷新 SNlM0e 和 push_id"""
        result = {"success": False, "snlm0e": "", "push_id": "", "error": ""}
        try:
            resp = self.session.get(self.BASE_URL)
            if resp.status_code != 200:
                result["error"] = f"HTTP {resp.status_code}"
                return result
            
            html = resp.text
            
            # 提取新的 SNlM0e
            snlm0e_patterns = [
                r'"SNlM0e":"([^"]+)"',
                r'SNlM0e["\s:]+["\']([^"\']+)["\']',
                r'"at":"([^"]+)"',
            ]
            new_snlm0e = ""
            for pattern in snlm0e_patterns:
                match = re.search(pattern, html)
                if match:
                    new_snlm0e = match.group(1)
                    break
            
            if new_snlm0e:
                self.snlm0e = new_snlm0e
                result["snlm0e"] = new_snlm0e
                if self.debug:
                    print(f"[DEBUG] SNlM0e 已刷新: {new_snlm0e[:30]}...")
            
            # 提取新的 push_id
            push_id_patterns = [
                r'"push[_-]?id["\s:]+["\'](feeds/[a-z0-9]+)["\']',
                r'push[_-]?id["\s:=]+["\'](feeds/[a-z0-9]+)["\']',
                r'feedName["\s:]+["\'](feeds/[a-z0-9]+)["\']',
                r'clientId["\s:]+["\'](feeds/[a-z0-9]+)["\']',
                r'(feeds/[a-z0-9]{14,})',
            ]
            new_push_id = ""
            for pattern in push_id_patterns:
                matches = re.findall(pattern, html, re.IGNORECASE)
                if matches:
                    new_push_id = matches[0]
                    break
            
            if new_push_id:
                self.push_id = new_push_id
                result["push_id"] = new_push_id
                if self.debug:
                    print(f"[DEBUG] push_id 已刷新: {new_push_id}")
            
            # 同时刷新 BL
            match = re.search(r'"cfb2h":"([^"]+)"', html)
            if match:
                self.bl = match.group(1)
                self._bl_fetched = True
            
            result["success"] = bool(new_snlm0e)
            if not new_snlm0e:
                result["error"] = "无法从页面提取 SNlM0e，Cookie 可能已完全失效"
            
            return result
            
        except Exception as e:
            result["error"] = str(e)
            return result

    def check_token_valid(self) -> bool:
        """
        检查当前 token 是否有效
        
        Returns:
            bool: True 表示有效，False 表示需要刷新
        """
        try:
            resp = self.session.get(self.BASE_URL, timeout=10.0)
            if resp.status_code != 200:
                return False
            
            # 检查页面是否包含登录状态标识
            if 'SNlM0e' not in resp.text:
                return False
            
            return True
        except Exception:
            return False

    async def async_refresh_tokens(self) -> dict:
        """异步刷新 Token"""
        result = {"success": False, "snlm0e": "", "push_id": "", "error": ""}
        try:
            resp = await self.async_session.get(self.BASE_URL)
            if resp.status_code != 200:
                result["error"] = f"HTTP {resp.status_code}"
                return result
            
            html = resp.text
            
            snlm0e_patterns = [
                r'"SNlM0e":"([^"]+)"',
                r'SNlM0e["\s:]+["\']([^"\']+)["\']',
                r'"at":"([^"]+)"',
            ]
            new_snlm0e = ""
            for pattern in snlm0e_patterns:
                match = re.search(pattern, html)
                if match:
                    new_snlm0e = match.group(1)
                    break
            
            if new_snlm0e:
                self.snlm0e = new_snlm0e
                result["snlm0e"] = new_snlm0e
                if self.debug:
                    print(f"[DEBUG] SNlM0e 已异步刷新: {new_snlm0e[:30]}...")
            
            push_id_patterns = [
                r'"push[_-]?id["\s:]+["\'](feeds/[a-z0-9]+)["\']',
                r'push[_-]?id["\s:=]+["\'](feeds/[a-z0-9]+)["\']',
                r'feedName["\s:]+["\'](feeds/[a-z0-9]+)["\']',
                r'clientId["\s:]+["\'](feeds/[a-z0-9]+)["\']',
                r'(feeds/[a-z0-9]{14,})',
            ]
            new_push_id = ""
            for pattern in push_id_patterns:
                matches = re.findall(pattern, html, re.IGNORECASE)
                if matches:
                    new_push_id = matches[0]
                    break
            
            if new_push_id:
                self.push_id = new_push_id
                result["push_id"] = new_push_id
                if self.debug:
                    print(f"[DEBUG] push_id 已异步刷新: {new_push_id}")
            
            match = re.search(r'"cfb2h":"([^"]+)"', html)
            if match:
                self.bl = match.group(1)
                self._bl_fetched = True
            
            result["success"] = bool(new_snlm0e)
            if not new_snlm0e:
                result["error"] = "无法从页面提取 SNlM0e，Cookie 可能已完全失效"
            
            return result
            
        except Exception as e:
            result["error"] = str(e)
            return result

    
    def _parse_content(self, content: Union[str, List[Dict]]) -> tuple:
        """解析 OpenAI 格式 content，返回 (text, images)"""
        if isinstance(content, str):
            return content, []
        
        text_parts = []
        images = []
        
        for item in content:
            if item.get("type") == "text":
                text_parts.append(item.get("text", ""))
            elif item.get("type") == "image_url":
                # 支持两种格式: {"url": "..."} 或直接字符串
                image_url_data = item.get("image_url", {})
                if isinstance(image_url_data, str):
                    url = image_url_data
                else:
                    url = image_url_data.get("url", "")
                
                if not url:
                    continue
                    
                if url.startswith("data:"):
                    # base64 格式: data:image/png;base64,xxxxx
                    match = re.match(r'data:([^;]+);base64,(.+)', url)
                    if match:
                        images.append({"mime_type": match.group(1), "data": match.group(2)})
                elif url.startswith("http://") or url.startswith("https://"):
                    # URL 格式，下载图片
                    try:
                        if self.debug:
                            print(f"[DEBUG] 尝试下载图片 URL: {url[:100]}...")
                        resp = httpx.get(url, timeout=30, follow_redirects=True)
                        if resp.status_code == 200:
                            mime = resp.headers.get("content-type", "image/jpeg").split(";")[0]
                            images.append({"mime_type": mime, "data": base64.b64encode(resp.content).decode()})
                            if self.debug:
                                print(f"[DEBUG] 图片下载成功: {len(resp.content)} bytes, mime: {mime}")
                        else:
                            if self.debug:
                                print(f"[DEBUG] 图片下载失败: HTTP {resp.status_code}")
                    except Exception as e:
                        if self.debug:
                            print(f"[DEBUG] 下载图片失败: {e}")
                else:
                    # 可能是纯 base64 字符串 (没有 data: 前缀)
                    try:
                        # 尝试解码验证是否是有效 base64
                        base64.b64decode(url[:100])  # 只验证前100字符
                        images.append({"mime_type": "image/png", "data": url})
                        if self.debug:
                            print(f"[DEBUG] 检测到纯 base64 图片数据")
                    except:
                        if self.debug:
                            print(f"[DEBUG] 无法识别的图片格式: {url[:50]}...")
        
        return " ".join(text_parts) if text_parts else "", images
    
    def _upload_image(self, image_data: bytes, mime_type: str = "image/jpeg") -> str:
        """
        上传图片到 Gemini 服务器
        
        Args:
            image_data: 图片二进制数据
            mime_type: 图片 MIME 类型
            
        Returns:
            str: 上传后的图片路径（带 token）
        """
        if not self.push_id:
            raise CookieExpiredError(
                "图片上传需要 push_id\n"
                "获取方法: 运行 python get_push_id.py 或从浏览器 Network 中获取"
            )
        
        try:
            upload_url = "https://push.clients6.google.com/upload/"
            filename = f"image_{random.randint(100000, 999999)}.png"
            
            # 浏览器必需的头
            browser_headers = {
                "accept": "*/*",
                "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
                "origin": "https://gemini.google.com",
                "referer": "https://gemini.google.com/",
                "sec-fetch-dest": "empty",
                "sec-fetch-mode": "cors",
                "sec-fetch-site": "same-site",
                "x-browser-channel": "stable",
                "x-browser-copyright": "Copyright 2025 Google LLC. All Rights reserved.",
                "x-browser-validation": "Aj9fzfu+SaGLBY9Oqr3S7RokOtM=",
                "x-browser-year": "2025",
                "x-client-data": "CIa2yQEIpbbJAQipncoBCNvaygEIk6HLAQiFoM0BCJaMzwEIkZHPAQiSpM8BGOyFzwEYsobPAQ==",
            }
            
            # 第一步：获取 upload_id
            init_headers = {
                **browser_headers,
                "content-type": "application/x-www-form-urlencoded;charset=utf-8",
                "push-id": self.push_id,
                "x-goog-upload-command": "start",
                "x-goog-upload-header-content-length": str(len(image_data)),
                "x-goog-upload-protocol": "resumable",
                "x-tenant-id": "bard-storage",
            }
            
            init_resp = self.session.post(upload_url, data={"File name": filename}, headers=init_headers)
            
            if self.debug:
                print(f"[DEBUG] 初始化上传状态: {init_resp.status_code}")
            
            # 检查初始化响应状态
            if init_resp.status_code == 401 or init_resp.status_code == 403:
                raise CookieExpiredError(
                    f"Cookie 已过期或无效 (HTTP {init_resp.status_code})\n"
                    "请重新获取以下信息:\n"
                    "1. __Secure-1PSID\n"
                    "2. __Secure-1PSIDTS\n"
                    "3. SNlM0e\n"
                    "4. push_id"
                )
            
            upload_id = init_resp.headers.get("x-guploader-uploadid")
            if not upload_id:
                raise CookieExpiredError(
                    f"未获取到 upload_id (状态码: {init_resp.status_code})\n"
                    "可能原因: Cookie 已过期，请重新获取所有 token"
                )
            
            if self.debug:
                print(f"[DEBUG] Upload ID: {upload_id[:50]}...")
            
            # 第二步：上传图片数据
            final_upload_url = f"{upload_url}?upload_id={upload_id}&upload_protocol=resumable"
            
            upload_headers = {
                **browser_headers,
                "content-type": "application/x-www-form-urlencoded;charset=utf-8",
                "push-id": self.push_id,
                "x-goog-upload-command": "upload, finalize",
                "x-goog-upload-offset": "0",
                "x-tenant-id": "bard-storage",
                "x-client-pctx": "CgcSBWjK7pYx",
            }
            
            upload_resp = self.session.post(
                final_upload_url,
                headers=upload_headers,
                content=image_data
            )
            
            if self.debug:
                print(f"[DEBUG] 上传数据状态: {upload_resp.status_code}")
                print(f"[DEBUG] 响应头: {dict(upload_resp.headers)}")
                print(f"[DEBUG] 响应内容完整: {upload_resp.text}")
            
            # 检查上传响应状态
            if upload_resp.status_code == 401 or upload_resp.status_code == 403:
                raise CookieExpiredError(
                    f"上传图片认证失败 (HTTP {upload_resp.status_code})\n"
                    "Cookie 已过期，请重新获取"
                )
            
            if upload_resp.status_code != 200:
                raise Exception(f"上传图片数据失败: {upload_resp.status_code}, 响应: {upload_resp.text[:200] if upload_resp.text else '(empty)'}")
            
            # 从响应中提取图片路径
            response_text = upload_resp.text
            image_path = None
            
            # 尝试解析 JSON
            try:
                response_json = json.loads(response_text)
                image_path = self._extract_image_path(response_json)
            except json.JSONDecodeError:
                # 如果不是 JSON，尝试从文本中提取路径
                match = re.search(r'/contrib_service/[^\s"\']+', response_text)
                if match:
                    image_path = match.group(0)
            
            # 验证图片路径完整性
            if not image_path:
                raise CookieExpiredError(
                    f"无法从响应中提取图片路径\n"
                    f"响应内容: {response_text[:300]}\n"
                    "可能原因: Cookie 已过期，请重新获取所有 token"
                )
            
            # 检查路径是否有效（长度足够即可，新版可能不带查询参数）
            if "/contrib_service/" in image_path:
                # 路径长度至少要有一定长度才是有效的
                if len(image_path) < 40:
                    raise CookieExpiredError(
                        f"图片路径不完整\n"
                        f"返回路径: {image_path}\n"
                        "原因: Cookie 已过期或权限不足\n"
                        "解决方法:\n"
                        "1. 重新登录 https://gemini.google.com\n"
                        "2. 更新 config.py 中的所有 token:\n"
                        "   - SECURE_1PSID\n"
                        "   - SECURE_1PSIDTS\n"
                        "   - SNLM0E\n"
                        "   - PUSH_ID"
                    )
            
            if self.debug:
                print(f"[DEBUG] 图片路径: {image_path}")
            
            return image_path
            
        except CookieExpiredError:
            raise
        except Exception as e:
            if self.debug:
                print(f"[DEBUG] 上传失败: {e}")
            raise Exception(f"图片上传失败: {e}")
    
    def _extract_image_path(self, data: Any) -> str:
        """从响应数据中递归提取图片路径"""
        if isinstance(data, str):
            if data.startswith("/contrib_service/"):
                return data
        elif isinstance(data, dict):
            for value in data.values():
                result = self._extract_image_path(value)
                if result:
                    return result
        elif isinstance(data, list):
            for item in data:
                result = self._extract_image_path(item)
                if result:
                    return result
        return None
    
    def _build_request_data(self, text: str, images: List[Dict] = None, image_paths: List[str] = None, model: str = None) -> str:
        """构建请求数据 - 基于真实请求格式"""
        # 会话上下文 (空字符串表示新对话)
        conv_id = self.conversation_id or ""
        resp_id = self.response_id or ""
        choice_id = self.choice_id or ""
        
        # 处理图片数据 - 格式: [[[path, 1, null, mime_type], filename], ...]
        image_data = None
        if image_paths and len(image_paths) > 0:
            image_data = []
            for i, path in enumerate(image_paths):
                mime_type = images[i]["mime_type"] if images and i < len(images) else "image/png"
                filename = f"image_{random.randint(100000, 999999)}.png"
                image_data.append([[path, 1, None, mime_type], filename])
        
        # 生成唯一会话 ID
        session_id = str(uuid.uuid4()).upper()
        timestamp = int(time.time() * 1000)
        
        # 模型映射: 将模型名称转换为 Gemini 内部模型标识
        # [[0]] = gemini-3.0-pro (Pro 版)
        # [[1]] = gemini-3.0-flash (快速版，默认)
        # [[3]] = gemini-3.0-flash-thinking (思考版)
        model_code = [[1]]  # 默认快速版
        if model:
            model_lower = model.lower()
            if "pro" in model_lower:
                model_code = [[0]]  # Pro 版
            elif "thinking" in model_lower or "think" in model_lower:
                model_code = [[3]]  # 思考版
            # flash 或其他情况保持默认 [[1]]
        
        # 构建内部 JSON 数组 (基于真实请求格式)
        # 第一个元素: [text, 0, null, image_data, null, null, 0]
        inner_data = [
            [text, 0, None, image_data, None, None, 0],
            ["zh-CN"],
            [conv_id, resp_id, choice_id, None, None, None, None, None, None, ""],
            self.snlm0e,
            None,  # 之前是 "test123"，改为 null
            None,
            [1],
            1,
            None,
            None,
            1,
            0,
            None,
            None,
            None,
            None,
            None,
            model_code,  # 模型选择字段
            0,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            1,
            None,
            None,
            [4],
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            [1],
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            0,
            None,
            None,
            None,
            None,
            None,
            session_id,
            None,
            [],
            None,
            None,
            None,
            None,
            [timestamp // 1000, (timestamp % 1000) * 1000000]
        ]
        
        # 序列化为 JSON 字符串
        inner_json = json.dumps(inner_data, ensure_ascii=False, separators=(',', ':'))
        
        # 外层包装
        outer_data = [None, inner_json]
        f_req_value = json.dumps(outer_data, ensure_ascii=False, separators=(',', ':'))
        
        return f_req_value

    
    def _parse_response(self, response_text: str) -> str:
        """解析 Gemini 原始响应文本"""
        try:
            lines = response_text.split("\n")
            final_text = ""
            generated_images_set = set()
            
            for line in lines:
                line = line.strip()
                if not line or line.startswith(")]}'") or line.isdigit():
                    continue
                
                try:
                    data = json.loads(line)
                    if isinstance(data, list) and data and isinstance(data[0], list):
                        actual_data = data[0]
                        if len(actual_data) >= 3 and actual_data[0] == "wrb.fr" and actual_data[2]:
                            inner_json = json.loads(actual_data[2])
                            
                            # 提取生成的图片
                            imgs = self._extract_generated_images(inner_json)
                            if imgs:
                                for img in imgs: generated_images_set.add(img)
                            
                            # 提取文本内容
                            if inner_json and len(inner_json) > 4 and inner_json[4]:
                                candidates = inner_json[4]
                                if candidates and len(candidates) > 0:
                                    candidate = candidates[0]
                                    if candidate and len(candidate) > 1 and candidate[1]:
                                        text = candidate[1][0] if isinstance(candidate[1], list) else candidate[1]
                                        if isinstance(text, str) and len(text) > len(final_text):
                                            final_text = text
                                            # 更新上下文 ID
                                            if len(inner_json) > 1 and inner_json[1]:
                                                if isinstance(inner_json[1], list):
                                                    if len(inner_json[1]) > 0: self.conversation_id = inner_json[1][0] or self.conversation_id
                                                    if len(inner_json[1]) > 1: self.response_id = inner_json[1][1] or self.response_id
                                            if len(candidate) > 0: self.choice_id = candidate[0] or self.choice_id
                except Exception:
                    continue
            
            # 处理媒体内容
            generated_images = list(generated_images_set)
            if generated_images:
                local_media_urls = [self._download_media_as_data_url(url) or url for url in generated_images]
                media_parts = [f"![生成的内容 {i+1}]({url})" for i, url in enumerate(local_media_urls)]
                media_text = "\n\n".join(media_parts)
                
                # 替换占位符
                if final_text:
                    cleaned_text = re.sub(r'https?://googleusercontent\.com/(?:image_generation_content|video_gen_chip)/\d+', '', final_text)
                    cleaned_text = re.sub(r'!\[.*?\]\(\)', '', cleaned_text).strip()
                    final_text = (cleaned_text + "\n\n" + media_text) if cleaned_text else media_text
                else:
                    final_text = media_text
            
            if final_text:
                # 简单清理和优化
                final_text = re.sub(r'https?://googleusercontent\.com/(?:image_generation_content|video_gen_chip)/\d+\s*', '', final_text)
                final_text = re.sub(r'!\[[^\]]*\]\(https://[^)]*googleusercontent\.com/gg/[^)]+\)', '', final_text)
                final_text = self._optimize_image_urls(final_text.strip())
                return final_text
                
        except Exception:
            pass
        
        return "无法解析响应"
    
    def _extract_generated_media(self, data: Any, depth: int = 0) -> List[str]:
        """从响应数据中递归提取生成的图片/视频 URL
        
        Gemini 会返回两个媒体（带水印和不带水印），我们只保留最后一个（不带水印）
        只提取 AI 生成的媒体 (/gg-dl/ 路径)，不提取用户上传的图片 (/gg/ 路径)
        """
        if depth > 30:  # 防止无限递归
            return []
        
        media_urls = []
        
        if isinstance(data, list):
            # 检查是否是媒体对结构: [[null, 1, "file1.png/mp4", "url1", ...], null, null, [null, 1, "file2.png/mp4", "url2", ...]]
            # 第一个是带水印的，第二个是不带水印的
            if (len(data) >= 1 and 
                isinstance(data[0], list) and len(data[0]) >= 4 and
                data[0][0] is None and 
                isinstance(data[0][1], int) and
                isinstance(data[0][2], str) and
                isinstance(data[0][3], str) and 
                data[0][3].startswith('https://') and
                'gg-dl/' in data[0][3]):  # 只匹配 AI 生成的媒体
                # 尝试找第二个媒体（不带水印）
                second_url = None
                if len(data) >= 4 and isinstance(data[3], list) and len(data[3]) >= 4:
                    if (data[3][0] is None and 
                        isinstance(data[3][3], str) and 
                        'gg-dl/' in data[3][3]):
                        second_url = data[3][3]
                
                # 优先使用第二个，否则用第一个
                url = second_url if second_url else data[0][3]
                if 'image_generation_content' not in url and 'video_gen_chip' not in url:
                    media_urls.append(url)
                    return media_urls
            
            # 检查是否是单个媒体数据结构: [null, 1, "filename.png/mp4", "https://...gg-dl/..."]
            if (len(data) >= 4 and 
                data[0] is None and 
                isinstance(data[1], int) and
                isinstance(data[2], str) and 
                isinstance(data[3], str) and 
                data[3].startswith('https://') and
                'gg-dl/' in data[3]):  # 只匹配 AI 生成的媒体
                url = data[3]
                if 'image_generation_content' not in url and 'video_gen_chip' not in url:
                    media_urls.append(url)
                    return media_urls
            
            # 递归搜索，收集所有媒体 URL
            all_found = []
            for item in data:
                found = self._extract_generated_media(item, depth + 1)
                if found:
                    all_found.extend(found)
            
            # 如果找到多个，返回最后一个（通常是不带水印的）
            if all_found:
                seen = set()
                unique = []
                for u in all_found:
                    if u not in seen:
                        seen.add(u)
                        unique.append(u)
                # 返回最后一个（不带水印）
                return [unique[-1]] if unique else []
                
        return media_urls
    
    def _extract_generated_images(self, data: Any, depth: int = 0) -> List[str]:
        """提取生成的媒体 URL"""
        return self._extract_generated_media(data, depth)
    
    def _download_media_as_data_url(self, url: str) -> str:
        """下载媒体文件并保存到本地缓存，返回本地代理 URL
        
        Args:
            url: 媒体文件的 URL
            
        Returns:
            str: 本地代理 URL 或 base64 data URL
                 下载失败时返回空字符串
        """
        try:
            # 先优化 URL 获取高清原图（仅对图片）
            if ("googleusercontent" in url or "ggpht" in url) and not any(ext in url.lower() for ext in ['.mp4', '.webm', 'video']):
                # 移除现有尺寸参数，添加原始尺寸参数 =s0
                url = re.sub(r'=w\d+(-h\d+)?(-[a-zA-Z]+)*$', '=s0', url)
                url = re.sub(r'=s\d+(-[a-zA-Z]+)*$', '=s0', url)
                url = re.sub(r'=h\d+(-[a-zA-Z]+)*$', '=s0', url)
                # 如果 URL 没有尺寸参数，添加 =s0
                if not url.endswith('=s0') and '=' not in url.split('/')[-1]:
                    url += '=s0'
            
            if self.debug:
                print(f"[DEBUG] 正在下载媒体 (高清): {url[:100]}...")
            
            # 使用当前会话下载（带认证 cookies）
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Accept": "image/webp,image/apng,image/*,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Referer": "https://gemini.google.com/",
            }
            resp = self.session.get(url, timeout=60.0, headers=headers)
            
            if self.debug:
                print(f"[DEBUG] 下载状态: {resp.status_code}, 大小: {len(resp.content)} bytes")
            
            if resp.status_code != 200:
                if self.debug:
                    print(f"[DEBUG] 下载媒体失败: HTTP {resp.status_code}")
                return ""
            
            # 检查内容是否为空或太小（可能是错误页面）
            if len(resp.content) < 100:
                if self.debug:
                    print(f"[DEBUG] 下载内容太小，可能是错误: {resp.content[:100]}")
                return ""
            
            # 根据内容检测文件类型
            content = resp.content
            if content[:8] == b'\x89PNG\r\n\x1a\n':
                ext = ".png"
                mime = "image/png"
            elif content[:3] == b'\xff\xd8\xff':
                ext = ".jpg"
                mime = "image/jpeg"
            elif content[:6] in (b'GIF87a', b'GIF89a'):
                ext = ".gif"
                mime = "image/gif"
            elif content[:4] == b'RIFF' and content[8:12] == b'WEBP':
                ext = ".webp"
                mime = "image/webp"
            elif content[4:8] == b'ftyp' or content[:4] == b'\x00\x00\x00\x1c':
                ext = ".mp4"
                mime = "video/mp4"
            else:
                ext = ".png"
                mime = "image/png"
            
            # 生成唯一文件名
            import os
            media_id = f"gen_{uuid.uuid4().hex[:16]}"
            
            # 保存到缓存目录
            cache_dir = os.path.join(os.path.dirname(__file__), "media_cache")
            os.makedirs(cache_dir, exist_ok=True)
            file_path = os.path.join(cache_dir, media_id + ext)
            
            with open(file_path, "wb") as f:
                f.write(content)
            
            if self.debug:
                print(f"[DEBUG] 媒体已保存: {file_path}")
            
            # 返回完整的媒体访问 URL (包含后缀名)
            media_path = f"/media/{media_id}{ext}"
            if self.media_base_url:
                return f"{self.media_base_url}{media_path}"
            return media_path
            
        except Exception:
            return ""
    
    def _optimize_image_urls(self, text: str) -> str:
        """优化文本中的 Google 图片 URL 为原始高清尺寸
        
        Google 图片 URL 参数说明:
        - =w400 或 =h400: 指定宽度或高度
        - =s400: 指定最大边长
        - =s0 或 =w0-h0: 原始尺寸
        """
        import re
        
        def optimize_url(url: str) -> str:
            # 匹配 googleusercontent 或 ggpht 图片 URL
            if "googleusercontent" not in url and "ggpht" not in url:
                return url
            # 移除现有尺寸参数，添加原始尺寸参数
            url = re.sub(r'=w\d+(-h\d+)?(-[a-zA-Z]+)*$', '=s0', url)
            url = re.sub(r'=s\d+(-[a-zA-Z]+)*$', '=s0', url)
            url = re.sub(r'=h\d+(-[a-zA-Z]+)*$', '=s0', url)
            # 如果 URL 没有尺寸参数，添加 =s0
            if not url.endswith('=s0') and '=' not in url.split('/')[-1]:
                url += '=s0'
            return url
        
        # 匹配 Markdown 图片语法和纯 URL
        # Markdown: ![alt](url)
        def replace_md_img(match):
            alt = match.group(1)
            url = match.group(2)
            return f"![{alt}]({optimize_url(url)})"
        
        text = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', replace_md_img, text)
        
        # 匹配独立的 Google 图片 URL
        def replace_url(match):
            return optimize_url(match.group(0))
        
        text = re.sub(r'https?://[^\s\)]+(?:googleusercontent|ggpht)[^\s\)]*', replace_url, text)
        
        return text

    


    def _robust_clean_text(self, text: str, is_final: bool = False) -> str:
        """
        强化清洗内核：
        1. 归一化换换行符。
        2. 剥离 Google 占位符。
        3. 擦除行内非法三反引号。
        4. [重要] 如果非最终包末尾出现了临时闭合符 (```)，将其剥离以防污染指纹。
        """
        if not text: return ""
        text = text.replace("\r\n", "\n")
        
        # 移除 URL 占位符
        text = re.sub(r'https?://googleusercontent\.com/(?:image_generation_content|video_gen_chip)/\d+\s*', '', text)
        text = re.sub(r'!\[.*?\]\(\)', '', text)
        
        # --- 强力反三反引号噪音逻辑 ---
        lines = text.split('\n')
        cleaned_lines = []
        for line in lines:
            if "```" in line and not line.strip().startswith("```"):
                line = line.replace("```", "")
            cleaned_lines.append(line)
        text = "\n".join(cleaned_lines)
        
        # --- 瞬态尾部垃圾治理 ---
        # 如果当前不是最终状态，且末尾出现了 ```，说明可能是 Gemini 尝试“提前预览闭合”
        # 我们将其切掉，避免它进入 sent_text 后导致下一包(删除了该符号)对齐失败
        if not is_final:
            text = re.sub(r'\n?```\s*$', '', text)
            
        return text

    async def chat_stream(self, messages: List[Dict[str, Any]] = None, model: str = None):
        """
        极健壮增量流式：应对 Gemini 频繁重绘/修正。
        采用"指纹指引"算法定位增量位置。
        使用 aiter_bytes() 手动拆行，减少缓冲层级，降低首 token 延迟。
        """
        # 如果 BL 还未异步获取过，先尝试异步获取
        if not getattr(self, '_bl_fetched', True):
            await self._async_fetch_bl()
        
        text_parts, images = [], []
        if messages:
            for msg in messages:
                role, content = msg.get("role", "user"), msg.get("content", "")
                if role == "user":
                    t, imgs = self._parse_content(content)
                    if t: text_parts.append(t)
                    if imgs: images.extend(imgs)
                elif role == "assistant" and content:
                    text_parts.append(f"[助手回复]: {content}")
                self.messages.append(Message(role=role, content=content))
            text = "\n\n".join(text_parts)
        else: text = ""
        
        if not text: raise ValueError("消息不能为空")
        
        url = f"{self.BASE_URL}/_/BardChatUi/data/assistant.lamda.BardFrontendService/StreamGenerate"
        params = {
            "bl": self.bl or "boq_assistant-bard-frontend-service_20240101.01_p0",
            "f.sid": "", "hl": "zh-CN",
            "_reqid": str(random.randint(100000, 999999)), "rt": "c"
        }
        
        model_id = self.model_ids.get("flash")
        if model:
            if "pro" in model.lower(): model_id = self.model_ids.get("pro")
            elif "think" in model.lower(): model_id = self.model_ids.get("thinking")
            
        req_data = self._build_request_data(text, images, [], model)
        form_data = {"f.req": req_data, "at": self.snlm0e}
        headers = {"x-goog-ext-525001261-jspb": json.dumps([1, None, None, None, model_id, None, None, 0, [4], None, None, 2])}
        
        completion_id = f"chatcmpl-{uuid.uuid4().hex[:8]}"
        created_at = int(time.time())
        sent_text = "" 
        
        try:
            async with self.async_session.stream("POST", url, params=params, data=form_data, headers=headers) as response:
                response.raise_for_status()
                
                # 使用 aiter_bytes() 手动拆行，减少 aiter_text/aiter_lines 的多层缓冲
                byte_buffer = b""
                async for chunk in response.aiter_bytes():
                    byte_buffer += chunk
                    # 按换行分割，保留不完整的最后一段
                    while b"\n" in byte_buffer:
                        line_bytes, byte_buffer = byte_buffer.split(b"\n", 1)
                        try:
                            line = line_bytes.decode("utf-8").strip()
                        except UnicodeDecodeError:
                            continue
                        
                        if not line or line.startswith(")]}'") or line.isdigit():
                            continue
                        
                        try:
                            data = json.loads(line)
                            if not isinstance(data, list) or not data: continue
                            
                            actual = data[0]
                            if len(actual) >= 3 and actual[0] == "wrb.fr" and actual[2]:
                                inner = json.loads(actual[2])
                                if inner and len(inner) > 4 and inner[4]:
                                    candidate = inner[4][0]
                                    if candidate and len(candidate) > 1:
                                        raw_full = candidate[1][0] if isinstance(candidate[1], list) else candidate[1]
                                        if not isinstance(raw_full, str): continue
                                        
                                        # 归一化处理
                                        clean_full = self._robust_clean_text(raw_full, is_final=False)
                                        
                                        # --- 增量引擎 v2 (Two-pass Alignment Algorithm) ---
                                        delta = ""
                                        
                                        # 策略 1: 弱 LCP 预判
                                        lcp_len = 0
                                        limit = min(len(sent_text), len(clean_full))
                                        while lcp_len < limit and sent_text[lcp_len] == clean_full[lcp_len]:
                                            lcp_len += 1
                                        
                                        if lcp_len >= len(sent_text) - 10:
                                            delta = clean_full[lcp_len:]
                                        else:
                                            # 策略 2: 偏移指纹搜索 (容错对齐)
                                            found_idx = -1
                                            matched_len = 0
                                            
                                            for offset in [0, 5, 12, 25]:
                                                if found_idx != -1: break
                                                if len(sent_text) < offset + 10: continue
                                                
                                                for f_len in [500, 200, 100, 50, 20, 10]:
                                                    if len(sent_text) < offset + f_len: continue
                                                    
                                                    fingerprint = sent_text[-(offset + f_len) : len(sent_text) - offset]
                                                    idx = clean_full.rfind(fingerprint)
                                                    
                                                    if idx != -1:
                                                        found_idx = idx
                                                        matched_len = f_len
                                                        delta = clean_full[idx + matched_len:]
                                                        break
                                            
                                            if found_idx == -1:
                                                delta = clean_full[lcp_len:]
                                        
                                        if delta:
                                            # --- 恶意叠加包自愈 ---
                                            if len(delta) > 50 and sent_text[:50] in delta:
                                                overlap_idx = delta.find(sent_text)
                                                if overlap_idx != -1:
                                                    delta = delta[overlap_idx + len(sent_text):]
                                            
                                            if delta:
                                                sent_text += delta
                                                yield f"data: {json.dumps({'id': completion_id, 'object': 'chat.completion.chunk', 'created': created_at, 'model': model or 'gemini', 'choices': [{'index': 0, 'delta': {'content': delta}, 'finish_reason': None}]})}\n\n"
                                        
                                        if len(inner) > 1 and inner[1]:
                                            if isinstance(inner[1], list):
                                                if len(inner[1]) > 0: self.conversation_id = inner[1][0] or self.conversation_id
                                                if len(inner[1]) > 1: self.response_id = inner[1][1] or self.response_id
                                        if len(candidate) > 0: self.choice_id = candidate[0] or self.choice_id
                        except: continue
                
                # 处理 buffer 中剩余数据
                if byte_buffer:
                    try:
                        line = byte_buffer.decode("utf-8").strip()
                        if line and not line.startswith(")]}'") and not line.isdigit():
                            data = json.loads(line)
                            if isinstance(data, list) and data:
                                actual = data[0]
                                if len(actual) >= 3 and actual[0] == "wrb.fr" and actual[2]:
                                    inner = json.loads(actual[2])
                                    if inner and len(inner) > 4 and inner[4]:
                                        candidate = inner[4][0]
                                        if candidate and len(candidate) > 1:
                                            raw_full = candidate[1][0] if isinstance(candidate[1], list) else candidate[1]
                                            if isinstance(raw_full, str):
                                                clean_full = self._robust_clean_text(raw_full, is_final=True)
                                                if len(clean_full) > len(sent_text):
                                                    delta = clean_full[len(sent_text):]
                                                    if delta:
                                                        sent_text += delta
                                                        yield f"data: {json.dumps({'id': completion_id, 'object': 'chat.completion.chunk', 'created': created_at, 'model': model or 'gemini', 'choices': [{'index': 0, 'delta': {'content': delta}, 'finish_reason': None}]})}\n\n"
                    except: pass
                    
                self.messages.append(Message(role="assistant", content=sent_text))
                yield f"data: {json.dumps({'id': completion_id, 'object': 'chat.completion.chunk', 'created': created_at, 'model': model or 'gemini', 'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]})}\n\n"
                yield "data: [DONE]\n\n"
        finally:
            pass

    def chat(self, messages: List[Dict[str, Any]] = None, model: str = None) -> ChatCompletionResponse:
        """非流式聊天"""
        text_parts, images = [], []
        if messages:
            for msg in messages:
                role, content = msg.get("role", "user"), msg.get("content", "")
                if role == "user":
                    t, imgs = self._parse_content(content)
                    if t: text_parts.append(t)
                    if imgs: images.extend(imgs)
                elif role == "assistant" and content:
                    text_parts.append(f"[助手回复]: {content}")
                self.messages.append(Message(role=role, content=content))
            text = "\n\n".join(text_parts)
        else: text = ""
        return self._send_request(text, images, model)

    def _send_request(self, text: str, images: List[Dict] = None, model: str = None) -> ChatCompletionResponse:
        """发送请求并收集结果 (非流式使用)"""
        url = f"{self.BASE_URL}/_/BardChatUi/data/assistant.lamda.BardFrontendService/StreamGenerate"
        params = {"bl": self.bl, "f.sid": "", "hl": "zh-CN", "_reqid": str(random.randint(100000, 999999)), "rt": "c"}
        model_id = self.model_ids.get("flash")
        if model:
            if "pro" in model.lower(): model_id = self.model_ids.get("pro")
            elif "think" in model.lower(): model_id = self.model_ids.get("thinking")
        req_data = self._build_request_data(text, images, [], model)
        form_data = {"f.req": req_data, "at": self.snlm0e}
        headers = {"x-goog-ext-525001261-jspb": json.dumps([1, None, None, None, model_id, None, None, 0, [4], None, None, 2])}
        resp = self.session.post(url, params=params, data=form_data, headers=headers, timeout=60.0)
        resp.raise_for_status()
        reply_text = self._parse_response(resp.text)
        self.messages.append(Message(role="assistant", content=reply_text))
        return ChatCompletionResponse(
            id=f"chatcmpl-{uuid.uuid4().hex[:8]}",
            created=int(time.time()),
            model=model or "gemini",
            choices=[ChatCompletionChoice(index=0, message=Message(role="assistant", content=reply_text), finish_reason="stop")]
        )

    def reset(self):
        self.conversation_id, self.response_id, self.choice_id, self.messages = "", "", "", []

    def get_history(self) -> List[Dict]:
        return [{"role": m.role, "content": m.content} for m in self.messages]

class OpenAICompatible:
    def __init__(self, client: GeminiClient):
        self.client = client
        self.chat = self.Chat(client)
    class Chat:
        def __init__(self, client: GeminiClient):
            self.client = client
            self.completions = self.Completions(client)
        class Completions:
            def __init__(self, client: GeminiClient):
                self.client = client
            def create(self, model: str = "gemini-web", messages: List[Dict] = None, stream: bool = False, **kwargs):
                if stream: return self.client.chat_stream(messages=messages, model=model)
                return self.client.chat(messages=messages, model=model)
