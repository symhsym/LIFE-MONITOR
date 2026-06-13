# LIFE-MONITOR

大模型驱动的人生模拟器网页原型，使用 DeepSeek Chat Completions API 生成随机穿越世界、年度纪事和玩家选择事件。

## 文件结构

- `index.html`：页面结构和初始设定面板。
- `styles.css`：界面样式。
- `app.js`：前端交互，只负责按钮、表单、状态显示和故事渲染。
- `server.py`：Python 调度层，负责读取 `skills/*.md`、组装提示词、请求 DeepSeek、解析模型 JSON。
- `dev-server.js`：旧版 Node 本地服务器，暂时保留作备用。
- `skills/*.md`：可调整的提示词文档，用于控制世界观、年度纪事、事件选择和类型色彩。

## 本地运行

推荐用 Python 版本：

```powershell
python server.py
```

然后访问：

```text
http://localhost:5173
```

如果 `5173` 被占用，服务器会自动尝试 `5174`、`5175` 等后续端口。

## 调度结构

当前架构把你更关心的 LLM 部分放在 Python 里：

```text
浏览器按钮
  -> app.js 收集玩家状态
  -> POST /api/game
  -> server.py 读取 skills 并组装 system prompt
  -> server.py 请求 DeepSeek
  -> server.py 解析模型 JSON
  -> app.js 渲染故事和选项
```

## 开发说明

- 输入 DeepSeek API Key 后开始游戏。
- API Key 只存在浏览器本地存储和本机请求中，不会写入项目文件。
- 后续优先改 `server.py` 和 `skills/*.md`，前端只在需要新增控件或改变界面时再改。
