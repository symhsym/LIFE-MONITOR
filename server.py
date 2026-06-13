from __future__ import annotations

import datetime as dt
import json
import mimetypes
import os
import secrets
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "demo_state.json"
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"


def load_env_file() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file()

DEFAULT_PORT = int(os.environ.get("PORT", "5173"))
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "").strip()
DEMO_ACCESS_CODE = os.environ.get("DEMO_ACCESS_CODE", "").strip()
DEMO_MODEL = os.environ.get("DEMO_MODEL", "deepseek-chat").strip()
DEMO_DAILY_REQUEST_LIMIT = int(os.environ.get("DEMO_DAILY_REQUEST_LIMIT", "200"))
DEMO_MAX_USERS_PER_DAY = int(os.environ.get("DEMO_MAX_USERS_PER_DAY", "5"))
DEMO_MAX_AGE = int(os.environ.get("DEMO_MAX_AGE", "100"))
DEMO_MAX_TOKENS = int(os.environ.get("DEMO_MAX_TOKENS", "1000"))
DEMO_MAX_REQUEST_BYTES = int(os.environ.get("DEMO_MAX_REQUEST_BYTES", "20000"))
STATE_LOCK = threading.Lock()

SKILL_FILES = [
    ("世界观生成", ROOT / "skills" / "worldbuilding.md"),
    ("年度纪事", ROOT / "skills" / "yearly_chronicle.md"),
    ("事件选择", ROOT / "skills" / "event_choices.md"),
    ("类型色彩", ROOT / "skills" / "genre_palette.md"),
]


class DemoError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def today_key() -> str:
    return dt.date.today().isoformat()


def load_demo_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"date": today_key(), "request_count": 0, "clients": []}

    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        state = {}

    if state.get("date") != today_key():
        return {"date": today_key(), "request_count": 0, "clients": []}

    state.setdefault("request_count", 0)
    state.setdefault("clients", [])
    return state


def save_demo_state(state: dict[str, Any]) -> None:
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def reserve_demo_request(headers: Any, payload: dict[str, Any]) -> None:
    if not DEEPSEEK_API_KEY:
        raise DemoError("服务器还没有配置 DEEPSEEK_API_KEY。请在 .env 或部署平台环境变量中设置。", 500)
    if not DEMO_ACCESS_CODE:
        raise DemoError("服务器还没有配置 DEMO_ACCESS_CODE。请先设置体验码。", 500)

    demo_code = headers.get("x-demo-code", "").strip()
    client_id = headers.get("x-client-id", "").strip()

    if not secrets.compare_digest(demo_code, DEMO_ACCESS_CODE):
        raise DemoError("体验码不正确。", 403)
    if not client_id or len(client_id) > 80:
        raise DemoError("缺少有效的客户端标识。请刷新页面后重试。", 400)

    if payload.get("mode") == "next_year" and int(payload.get("age") or 0) >= DEMO_MAX_AGE:
        raise DemoError(f"Demo 年龄上限是 {DEMO_MAX_AGE} 岁。", 429)

    with STATE_LOCK:
        state = load_demo_state()
        clients = state["clients"]

        if client_id not in clients:
            if len(clients) >= DEMO_MAX_USERS_PER_DAY:
                raise DemoError(f"今日 Demo 名额已满，最多 {DEMO_MAX_USERS_PER_DAY} 人使用。", 429)
            clients.append(client_id)

        if state["request_count"] >= DEMO_DAILY_REQUEST_LIMIT:
            raise DemoError(f"今日 Demo 请求次数已达上限：{DEMO_DAILY_REQUEST_LIMIT} 次。", 429)

        state["request_count"] += 1
        save_demo_state(state)


def load_skills() -> str:
    docs: list[str] = []
    for title, path in SKILL_FILES:
        docs.append(f"# {title}\n{path.read_text(encoding='utf-8')}")
    return "\n\n---\n\n".join(docs)


def build_system_prompt(skills: str) -> str:
    return f"""
你是一个大模型驱动的人生模拟器游戏引擎。你必须主要依赖临场生成，不要使用固定剧本。

你会收到两种 mode：

1. create_world：
   根据玩家初始设定生成开局穿越世界、世界观核心、大致人生走向。
   这一阶段只做世界和命运基调，不生成某一年的年度纪事。

2. next_year：
   年龄推进一年，只生成当前这一年的纪事。
   不是每年都有事件，hasEvent 应该有明显随机性，建议约 35% 到 50% 年份有可选择事件。

必须只输出 JSON，不要输出 Markdown。

create_world 输出 JSON：
{{
  "age": 0,
  "world": "世界名或世界标签",
  "title": "世界设定标题",
  "worldDirection": "世界观和大致人生走向，中文，180-320字",
  "summary": "压缩到120字以内的长期状态摘要，供下一轮继续",
  "hasEvent": false,
  "choices": []
}}

next_year 输出 JSON：
{{
  "age": 数字,
  "world": "世界名或世界标签",
  "title": "本年标题",
  "chronicle": "本年纪事，中文，180-380字，故事性强",
  "summary": "压缩到120字以内的长期状态摘要，供下一轮继续",
  "hasEvent": 布尔值,
  "choices": [
    {{ "id": "A", "text": "选项文本，20字以内" }},
    {{ "id": "B", "text": "选项文本，20字以内" }}
  ]
}}

规则：
- 开局必须随机穿越到一个世界，可以是玄幻、科幻、恐怖、悬疑、现实异变或混合类型。
- 世界设定要吸引人，有画面、有伏笔、有长期方向，但不要提前写完整结局。
- 年度纪事每年都要输出；可选择事件不是每年都有。
- choices 只有 hasEvent 为 true 时才给 2 到 4 个；hasEvent 为 false 时 choices 为空数组。
- 年龄不得超过 {DEMO_MAX_AGE} 岁。
- 尊重玩家初始数值：颜值、智商、家境、运气会影响处境和机会，但不要简单机械加减分。
- 如果 user 传入 selectedChoice，要让选择产生具体后果。
- 前端只展示当前年份，不展示历史，所以 summary 必须保留继续推进所需的关键记忆。

下面是可由开发者调整的 skills 文档，请优先遵守：
{skills or "暂无 skills 文档，按默认规则运行。"}
""".strip()


def call_deepseek(payload: dict[str, Any]) -> dict[str, Any]:
    skills = load_skills()
    request_body = {
        "model": DEMO_MODEL,
        "temperature": 1.05,
        "max_tokens": DEMO_MAX_TOKENS,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": build_system_prompt(skills)},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=2)},
        ],
    }

    request = urllib.request.Request(
        DEEPSEEK_URL,
        data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise DemoError(f"DeepSeek 请求失败：{error.code} {detail[:300]}", 502) from error
    except urllib.error.URLError as error:
        raise DemoError(f"无法连接 DeepSeek：{error.reason}", 502) from error

    data = json.loads(raw)
    content = data.get("choices", [{}])[0].get("message", {}).get("content")
    if not content:
        raise DemoError("DeepSeek 没有返回故事内容。", 502)

    try:
        result = json.loads(content)
    except json.JSONDecodeError as error:
        raise DemoError("DeepSeek 返回的不是合法 JSON。可以在 skills 文档里强化输出格式。", 502) from error

    return normalize_result(result, payload)


def normalize_result(result: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    mode = payload.get("mode")
    if mode == "create_world":
        result.setdefault("age", 0)
        result.setdefault("world", "未知世界")
        result.setdefault("title", "世界初成")
        result.setdefault("worldDirection", result.get("chronicle") or "这个世界仍笼罩在未知之中。")
        result.setdefault("summary", result.get("worldDirection") or "")
        result["hasEvent"] = False
        result["choices"] = []
        return result

    fallback_age = min(int(payload.get("age") or 0) + 1, DEMO_MAX_AGE)
    result.setdefault("age", fallback_age)
    result["age"] = min(int(result.get("age") or fallback_age), DEMO_MAX_AGE)
    result.setdefault("world", payload.get("world") or "未知世界")
    result.setdefault("worldDirection", payload.get("worldDirection") or "")
    result.setdefault("title", "无题纪事")
    result.setdefault("chronicle", "这一年悄然过去，命运暂时没有留下清晰的文字。")
    result.setdefault("summary", payload.get("summary") or "")
    result["hasEvent"] = bool(result.get("hasEvent"))
    if not isinstance(result.get("choices"), list) or not result["hasEvent"] or result["age"] >= DEMO_MAX_AGE:
        result["choices"] = []
        result["hasEvent"] = False
    return result


class LifeMonitorHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.serve_static()

    def do_POST(self) -> None:
        if self.path == "/api/game":
            self.handle_game()
            return
        self.send_json({"error": "Not found"}, status=404)

    def handle_game(self) -> None:
        try:
            request_data = self.read_json_body()
            payload = request_data.get("payload") or {}
            reserve_demo_request(self.headers, payload)
            result = call_deepseek(payload)
            self.send_json(result)
        except DemoError as error:
            self.send_json({"error": str(error)}, status=error.status)
        except Exception as error:
            self.send_json({"error": str(error)}, status=500)

    def serve_static(self) -> None:
        url_path = self.path.split("?", 1)[0]
        relative = "index.html" if url_path == "/" else url_path.lstrip("/")
        file_path = (ROOT / relative).resolve()

        if ROOT not in file_path.parents and file_path != ROOT:
            self.send_error(403)
            return

        if not file_path.is_file():
            self.send_error(404)
            return

        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        if file_path.suffix in {".html", ".css", ".js", ".md"}:
            content_type += "; charset=utf-8"

        content = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length > DEMO_MAX_REQUEST_BYTES:
            raise DemoError(f"请求体过大，最大允许 {DEMO_MAX_REQUEST_BYTES} 字节。", 413)

        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw or "{}")

    def send_json(self, data: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        sys.stdout.write("%s - %s\n" % (self.address_string(), format % args))


def run_server() -> None:
    for port in range(DEFAULT_PORT, DEFAULT_PORT + 6):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), LifeMonitorHandler)
        except OSError:
            continue
        print(f"Life simulator running at http://127.0.0.1:{port}")
        print(f"Demo limits: {DEMO_MAX_USERS_PER_DAY} users/day, {DEMO_DAILY_REQUEST_LIMIT} requests/day, age <= {DEMO_MAX_AGE}")
        server.serve_forever()
        return
    raise RuntimeError("没有可用端口，请检查 5173-5178 是否被占用。")


if __name__ == "__main__":
    run_server()
