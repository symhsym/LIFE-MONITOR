# LIFE-MONITOR

大模型驱动的人生模拟器网页 Demo，使用 DeepSeek Chat Completions API 生成随机穿越世界、年度纪事和玩家选择事件。

## 文件结构

- `index.html`：页面结构和初始设定面板。
- `styles.css`：白色简洁界面和手机端适配。
- `app.js`：前端交互，只负责按钮、表单、状态显示和故事渲染。
- `server.py`：Python 调度层，负责安全限制、读取 `skills/*.md`、组装提示词、请求 DeepSeek、解析模型 JSON。
- `skills/*.md`：可调整的提示词文档，用于控制世界观、年度纪事、事件选择和类型色彩。

## 安全 Demo 配置

复制示例环境变量：

```powershell
Copy-Item .env.example .env
```

编辑 `.env`：

```text
DEEPSEEK_API_KEY=sk-your-deepseek-key
DEMO_ACCESS_CODE=LIFE2026
DEMO_DAILY_REQUEST_LIMIT=200
DEMO_MAX_USERS_PER_DAY=5
DEMO_MAX_AGE=100
DEMO_MAX_TOKENS=1000
DEMO_MAX_REQUEST_BYTES=20000
```

注意：

- `.env` 已被 `.gitignore` 忽略，不要提交真实 API Key。
- 前端只输入体验码，不暴露 DeepSeek API Key。
- `demo_state.json` 会记录当天请求次数和客户端名额，也已被 `.gitignore` 忽略。

## 本地运行

如果你使用 conda，先看 [SETUP_VSCODE.md](./SETUP_VSCODE.md) 完成 VS Code 调试环境配置。

```powershell
python server.py
```

然后访问：

```text
http://localhost:5173
```

如果 `5173` 被占用，服务器会自动尝试 `5174`、`5175` 等后续端口。

## Demo 限制

- 必须输入体验码。
- 每天最多 `DEMO_MAX_USERS_PER_DAY` 个客户端使用，默认 5。
- 每天最多 `DEMO_DAILY_REQUEST_LIMIT` 次模型请求，默认 200。
- 年龄最多推进到 `DEMO_MAX_AGE` 岁，默认 100。
- 每次请求体和模型输出 token 都有限制，避免被刷爆费用。
