# LIFE-MONITOR

大模型驱动的人生模拟器网页原型，使用 DeepSeek Chat Completions API 生成随机穿越世界、年度纪事和玩家选择事件。

## 文件结构

- `index.html`：页面结构和初始设定面板。
- `styles.css`：界面样式。
- `app.js`：游戏状态、DeepSeek 请求、年度推进逻辑。
- `dev-server.js`：本地服务器，负责网页文件和 `/api/deepseek` 代理，避免浏览器 CORS 问题。
- `skills/*.md`：可调整的提示词文档，用于控制世界观、年度纪事、事件选择和类型色彩。

## 本地运行

```powershell
node dev-server.js
```

然后访问：

```text
http://localhost:5173
```

如果 `5173` 被占用，服务器会自动尝试 `5174`、`5175` 等后续端口。

## 开发说明

- 输入 DeepSeek API Key 后开始游戏。
- API Key 只存在浏览器本地存储和本机请求中，不会写入项目文件。
- 当前版本通过本地 `/api/deepseek` 代理请求 DeepSeek，避免前端直连 API 时遇到 CORS 问题。
- 后续可以直接编辑 `skills/*.md` 调整叙事风格、事件频率和世界观生成规则。
