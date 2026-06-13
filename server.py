from __future__ import annotations

import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEFAULT_PORT = int(os.environ.get("PORT", "5173"))

SKILL_FILES = [
    ("世界观生成", ROOT / "skills" / "worldbuilding.md"),
    ("年度纪事", ROOT / "skills" / "yearly_chronicle.md"),
    ("事件选择", ROOT / "skills" / "event_choices.md"),
    ("类型色彩", ROOT / "skills" / "genre_palette.md"),
]


def load_skills() -> str:
    docs: list[str] = []
    for title, path in SKILL_FILES:
      docs.append(f"# {title}\n{path.read_text(encoding='utf-8')}")
    return "\n\n---\n\n".join(docs)


def build_system_prompt(skills: str) -> str:
    return f"""
你是一个大模型驱动的人生模拟器游戏引擎。你必须主要依赖临场生成，不要使用固定剧本。

你会收到两种 mode：
1. start：生成开局穿越世界、角色初始处境、0 岁或初始年龄的第一段纪事。
2. next_year：年龄推进一年，生成这一年的纪事。不是每年都有事件，hasEvent 应该有明显随机性，建议约 35% 到 50% 年份有可选择事件。

必须只输出 JSON，不要输出 Markdown。JSON 格式：
{{
  "age": 数字,
  "world": "世界名或世界标签",
  "title": "本段标题",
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
- 故事要吸引人，有画面、有伏笔、有后果，但不要替玩家做过多重大选择。
- 年度纪事每年都要输出；可选择事件不是每年都有。
- choices 只有 hasEvent 为 true 时才给 2 到 4 个；hasEvent 为 false 时 choices 为空数组。
- 尊重玩家初始数值：颜值、智商、家境、运气会影响处境和机会，但不要简单机械加减分。
- 如果 user 传入 selectedChoice，要让选择产生具体后果。

下面是可由开发者调整的 skills 文档，请优先遵守：
{skills or "暂无 skills 文档，按默认规则运行。"}
""".strip()


def call_deepseek(api_key: str, model: str, payload: dict[str, Any]) -> dict[str, Any]:
    skills = load_skills()
    request_body = {
        "model": model or "deepseek-chat",
        "temperature": 1.05,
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
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"DeepSeek 请求失败：{error.code} {detail[:300]}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"无法连接 DeepSeek：{error.reason}") from error

    data = json.loads(raw)
    content = data.get("choices", [{}])[0].get("message", {}).get("content")
    if not content:
        raise RuntimeError("DeepSeek 没有返回故事内容。")

    try:
        result = json.loads(content)
    except json.JSONDecodeError as error:
        raise RuntimeError("DeepSeek 返回的不是合法 JSON。可以在 skills 文档里强化输出格式。") from error

    return normalize_result(result, payload)


def normalize_result(result: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    fallback_age = int(payload.get("age") or 0) + (0 if payload.get("mode") == "start" else 1)
    result.setdefault("age", fallback_age)
    result.setdefault("world", payload.get("world") or "未知世界")
    result.setdefault("title", "无题纪事")
    result.setdefault("chronicle", "这一年悄然过去，命运暂时没有留下清晰的文字。")
    result.setdefault("summary", payload.get("summary") or "")
    result["hasEvent"] = bool(result.get("hasEvent"))
    if not isinstance(result.get("choices"), list) or not result["hasEvent"]:
        result["choices"] = []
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
        api_key = self.headers.get("x-deepseek-key", "").strip()
        if not api_key:
            self.send_json({"error": "缺少 DeepSeek API Key。"}, status=401)
            return

        try:
            request_data = self.read_json_body()
            result = call_deepseek(
                api_key=api_key,
                model=request_data.get("model") or "deepseek-chat",
                payload=request_data.get("payload") or {},
            )
            self.send_json(result)
        except Exception as error:
            self.send_json({"error": str(error)}, status=502)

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
        server.serve_forever()
        return
    raise RuntimeError("没有可用端口，请检查 5173-5178 是否被占用。")


if __name__ == "__main__":
    run_server()
